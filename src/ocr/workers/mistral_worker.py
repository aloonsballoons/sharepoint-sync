"""
Mistral OCR worker for optical character recognition using Mistral's OCR API.
"""

import base64
import tempfile
import re
import sys
import logging
from pathlib import Path
from typing import Optional, Dict, Any

# Add src to path for imports
sys.path.append(str(Path(__file__).parent.parent.parent))
from utils.rate_limiter import mistral_client as rate_limited_client
from ..base_worker import BaseOCRWorker
try:
    from ...utils.exceptions import ConfigurationError, ContentExtractionError, RateLimitError, OCRConfigurationError, OCRExtractionError
except ImportError:
    # Fallback for when running tests or direct execution
    import sys
    from pathlib import Path
    sys.path.append(str(Path(__file__).parent.parent.parent))
    from utils.exceptions import ConfigurationError, ContentExtractionError, RateLimitError, OCRConfigurationError, OCRExtractionError

logger = logging.getLogger(__name__)

def is_base64_encoded(text: str) -> bool:
    """
    Check if text appears to be base64 encoded content.
    
    Args:
        text: Text to check
        
    Returns:
        True if text appears to be base64 encoded
    """
    if not text or len(text) < 10:
        return False
    
    # Check for base64 patterns
    base64_pattern = re.compile(r'^[A-Za-z0-9+/]*={0,2}$')
    
    # Remove whitespace and check if it matches base64 pattern
    clean_text = text.strip().replace('\n', '').replace(' ', '')
    
    # Base64 encoded content is usually long and matches the pattern
    if len(clean_text) > 100 and base64_pattern.match(clean_text):
        # Try to decode to verify it's valid base64
        try:
            base64.b64decode(clean_text)
            return True
        except Exception:
            return False
    
    return False

class MistralOCRWorker(BaseOCRWorker):
    """OCR worker using Mistral's official OCR API."""
    
    def __init__(self, api_key: str = None, config: Dict[str, Any] = None, **kwargs):
        """
        Initialize Mistral OCR worker.
        
        Args:
            api_key: Mistral API key
            config: Configuration dictionary
            **kwargs: Additional arguments (ignored for compatibility)
        """
        super().__init__(config)
        
        # Get API key from parameter or config
        self.api_key = api_key or (config or {}).get('mistral_api_key') if config else api_key
        
        # Raise exception if no API key is provided
        if not self.api_key:
            error_msg = "Mistral API key not found"
            logger.error(error_msg)
            raise OCRConfigurationError(error_msg)
        
        # Initialize Mistral client
        try:
            from mistralai import Mistral
            self.client = Mistral(api_key=self.api_key)
            logger.debug("Mistral client initialized successfully")
        except ImportError:
            error_msg = "mistralai package not installed. Install with: pip install mistralai"
            logger.error(error_msg)
            self.client = None
        
        # Retry settings
        self.max_retries = 3
    
    
    def _is_valid_ocr_result(self, text: str) -> bool:
        """
        Validate OCR result quality to reject obviously corrupted output.
        
        Args:
            text: OCR extracted text
            
        Returns:
            True if text appears valid, False if corrupted
        """
        if not text or len(text) < 5:
            return False
            
        # Check for excessive repetition (sign of hallucination)
        words = text.split()
        if len(words) > 20:
            # Count repeated phrases
            word_counts = {}
            for word in words:
                word_counts[word] = word_counts.get(word, 0) + 1
            
            # If any word appears more than 30% of the time, it's likely corrupted
            max_count = max(word_counts.values())
            if max_count > len(words) * 0.3:
                return False
        
        # Check for mixed script corruption (unexpected Chinese chars in English text)
        chinese_chars = sum(1 for char in text if '\u4e00' <= char <= '\u9fff')
        if chinese_chars > len(text) * 0.1:  # More than 10% Chinese chars is suspicious
            return False
            
        # Check for excessive repetition of phrases
        if len(text) > 1000:
            # Look for repeated substrings
            sample = text[:500]  # Check first 500 chars
            for i in range(50, min(200, len(sample))):
                substring = sample[:i]
                if text.count(substring) > 3:  # Same phrase repeated more than 3 times
                    return False
        
        return True
    
    def _process_structured_ocr_response(self, result_dict: dict, file_path: Optional[str] = None) -> str:
        """
        Process structured OCR response and return appropriate format.
        
        Args:
            result_dict: Full OCR response dictionary
            file_path: Optional file path for logging
            
        Returns:
            Processed content (JSON or text depending on quality)
        """
        import json
        
        # Extract text content for validation
        text_parts = []
        for page in result_dict['pages']:
            if 'markdown' in page and page['markdown']:
                text_parts.append(page['markdown'])
        
        if not text_parts:
            logger.warning(f"No text content found in OCR response for {file_path or 'unknown file'}")
            return ""
        
        extracted_text = '\n\n'.join(text_parts)
        
        # Validate text quality
        if not self._is_valid_ocr_result(extracted_text):
            logger.warning(f"OCR result appears corrupted for {file_path or 'unknown file'} - rejecting")
            return ""
        
        # For high-quality results, return structured JSON with metadata
        if self._is_high_quality_ocr(extracted_text, result_dict):
            structured_result = {
                "ocr_type": "mistral_structured",
                "content": extracted_text,
                "pages": result_dict['pages'],
                "metadata": {
                    "model": result_dict.get('model', 'unknown'),
                    "pages_processed": result_dict.get('usage_info', {}).get('pages_processed', 0),
                    "doc_size_bytes": result_dict.get('usage_info', {}).get('doc_size_bytes', 0)
                }
            }
            return json.dumps(structured_result, ensure_ascii=False)
        else:
            # For simpler content, return just the text
            return extracted_text
    
    def _is_high_quality_ocr(self, text: str, result_dict: dict) -> bool:
        """
        Determine if OCR result is high quality enough to preserve structure.
        
        Args:
            text: Extracted text content
            result_dict: Full OCR response
            
        Returns:
            True if should preserve as structured JSON
        """
        # Check if content has markdown structure worth preserving
        has_structure = any([
            '# ' in text,  # Headers
            '## ' in text,  # Subheaders
            '- ' in text,   # Lists
            '![' in text,   # Images
            '**' in text,   # Bold text
            len(text) > 200  # Substantial content
        ])
        
        # Check if there are embedded images
        has_images = any(
            page.get('images', []) for page in result_dict.get('pages', [])
        )
        
        # Preserve structure if it has meaningful formatting or images
        return has_structure or has_images
    
    
    def _encode_to_base64(self, content: bytes) -> str:
        """Encode content to base64."""
        return base64.b64encode(content).decode('utf-8')
    
    def _call_mistral_ocr_api(self, content_base64: str, content_type: str) -> str:
        """
        Call Mistral OCR API to extract text from document or image.
        
        Args:
            content_base64: Base64 encoded content
            content_type: Type of content ("pdf" or "image")
            
        Returns:
            Extracted text content
        """
        if not self.client:
            error_msg = "Mistral client not initialized"
            logger.error(error_msg)
            return f"[OCR Error: {error_msg}]"
        
        for attempt in range(self.max_retries):
            try:
                logger.debug(f"Calling Mistral OCR API (attempt {attempt + 1})")
                
                if content_type == "pdf":
                    document_data = {
                        "type": "document_url",
                        "document_url": f"data:application/pdf;base64,{content_base64}"
                    }
                else:  # image
                    document_data = {
                        "type": "image_url", 
                        "image_url": f"data:image/jpeg;base64,{content_base64}"
                    }
                
                ocr_response = self.client.ocr.process(
                    model="mistral-ocr-latest",
                    document=document_data,
                    include_image_base64=True
                )
                
                # Extract text from response
                if hasattr(ocr_response, 'text'):
                    return ocr_response.text
                elif hasattr(ocr_response, 'content'):
                    return ocr_response.content
                elif hasattr(ocr_response, 'extracted_text'):
                    return ocr_response.extracted_text
                else:
                    # Try to access as dict
                    if hasattr(ocr_response, 'model_dump'):
                        result_dict = ocr_response.model_dump()
                    elif isinstance(ocr_response, dict):
                        result_dict = ocr_response
                    else:
                        result_dict = {}
                    
                    if 'text' in result_dict:
                        return result_dict['text']
                    elif 'content' in result_dict:
                        return result_dict['content']
                    elif 'pages' in result_dict and result_dict['pages']:
                        # Return the full structured OCR response
                        return self._process_structured_ocr_response(result_dict)
                    
                    logger.warning(f"Unexpected Mistral OCR response format: {result_dict}")
                    return ""
                
            except Exception as e:
                error_msg = str(e)
                logger.warning(f"Mistral OCR API error (attempt {attempt + 1}): {error_msg}")
                
                if "rate limit" in error_msg.lower():
                    logger.warning(f"Rate limit hit, retrying with exponential backoff: {error_msg}")
                    import time
                    time.sleep(2 ** attempt)  # Exponential backoff
                    continue
                elif "unauthorized" in error_msg.lower() or "invalid" in error_msg.lower():
                    error_msg = "Invalid API key"
                    logger.error(error_msg)
                    return f"[OCR Error: {error_msg}]"
                elif attempt == self.max_retries - 1:
                    logger.error(f"Final attempt failed: {error_msg}")
                    return f"[OCR Error: {error_msg}]"
        
        return "[OCR Error: All retry attempts failed]"
    
    def extract_pdf_with_ocr(self, file_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract text from PDF using Mistral OCR.
        
        Args:
            file_content: Raw PDF content
            file_path: Optional file path for logging
            
        Returns:
            Extracted text content
        """
        try:
            # Use Mistral OCR with direct PDF base64 encoding
            logger.info(f"Processing PDF with Mistral OCR: {file_path or 'unknown'}")
            
            # Encode PDF to base64
            pdf_base64 = self._encode_to_base64(file_content)
            
            # Call Mistral OCR API
            result = self._call_mistral_ocr_api(pdf_base64, "pdf")
            
            if result and not result.startswith("[OCR Error"):
                logger.info(f"Successfully extracted text from PDF: {len(result)} characters")
                return result
            else:
                warning_msg = f"Mistral OCR failed for PDF: {result}"
                logger.warning(warning_msg)
                return result or "[No text extracted from PDF]"
                
        except Exception as e:
            error_msg = f"PDF OCR extraction error for {file_path}: {e}"
            logger.error(error_msg)
            return f"[PDF OCR extraction error: {str(e)}]"
    
    def extract_image_with_ocr(self, file_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract text from image using Mistral OCR.
        
        Args:
            file_content: Raw image content
            file_path: Optional file path for logging
            
        Returns:
            Extracted text content
        """
        try:
            # Process image with Mistral OCR
            from PIL import Image
            import io
            
            # Load and optimize image
            image = Image.open(io.BytesIO(file_content))
            
            # Convert to RGB if necessary
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            # Resize if too large for API
            if image.size[0] > 2048 or image.size[1] > 2048:
                image.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
            
            # Convert to base64
            img_buffer = io.BytesIO()
            image.save(img_buffer, format='PNG', optimize=True)
            img_base64 = self._encode_to_base64(img_buffer.getvalue())
            
            # Extract text using Mistral OCR
            result = self._call_mistral_ocr_api(img_base64, "image")
            
            return result or "[No text extracted from image]"
                
        except ImportError as e:
            error_msg = f"Required library not installed: {e}"
            logger.error(error_msg)
            return f"[OCR requires PIL - install with: pip install Pillow]"
        except Exception as e:
            error_msg = f"Image OCR extraction error for {file_path}: {e}"
            logger.error(error_msg)
            return f"[Image OCR extraction error: {str(e)}]"
    
    def test_api_connection(self) -> bool:
        """
        Test if the Mistral OCR API is accessible with current credentials.
        
        Returns:
            True if API is accessible, False otherwise
        """
        if not self.client:
            error_msg = "Mistral client not initialized"
            logger.error(error_msg)
            return False
            
        try:
            # Create a small test image (1x1 white pixel)
            from PIL import Image
            import io
            
            test_image = Image.new('RGB', (1, 1), color='white')
            img_buffer = io.BytesIO()
            test_image.save(img_buffer, format='PNG')
            test_base64 = self._encode_to_base64(img_buffer.getvalue())
            
            # Test API call using official client
            document_data = {
                "type": "image_url",
                "image_url": f"data:image/png;base64,{test_base64}"
            }
            
            ocr_response = self.client.ocr.process(
                model="mistral-ocr-latest",
                document=document_data,
                include_image_base64=True
            )
            
            logger.info("Mistral OCR API connection test successful")
            return True
                
        except Exception as e:
            error_msg = str(e)
            if "unauthorized" in error_msg.lower() or "invalid" in error_msg.lower():
                error_msg = "Mistral OCR API authentication failed - check API key"
                logger.error(error_msg)
            else:
                error_msg = f"Mistral OCR API connection test failed: {e}"
                logger.error(error_msg)
            return False
    
    def extract_text(self, file_content: bytes, file_path: Optional[Path] = None) -> str:
        """
        Extract text from file content using Mistral OCR.
        
        Args:
            file_content: Raw file bytes
            file_path: Optional file path for context
            
        Returns:
            Extracted text content
        """
        # Determine file type and use appropriate extraction method
        if file_path:
            file_extension = file_path.suffix.lower()
            if file_extension == '.pdf':
                return self.extract_pdf_with_ocr(file_content, str(file_path))
            elif file_extension in ['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.tiff']:
                return self.extract_image_with_ocr(file_content, str(file_path))
        
        # Try PDF first, then image
        try:
            return self.extract_pdf_with_ocr(file_content, str(file_path) if file_path else None)
        except:
            return self.extract_image_with_ocr(file_content, str(file_path) if file_path else None)
    
    def is_available(self) -> bool:
        """Check if Mistral OCR is properly configured."""
        return bool(self.client and self.api_key)
    
    def get_name(self) -> str:
        """Get the name of the OCR worker."""
        return "Mistral OCR Worker"