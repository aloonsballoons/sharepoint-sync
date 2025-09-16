"""
Universal content enhancement pipeline.

Standardized flow: Native Extraction → Quality Assessment → PDF Conversion → PDF Extraction → OCR
"""

import logging
from typing import Optional
from pathlib import Path
import sys

# Add src to path for imports
sys.path.append(str(Path(__file__).parent.parent))
from utils.rate_limiter import RateLimitedClient, RateLimitConfig
try:
    from ..utils.exceptions import (
        SharePointExtractionError, AuthenticationError, SiteAccessError, 
        ContentExtractionError, ConfigurationError, RateLimitError
    )
except ImportError:
    # Fallback for when running tests or direct execution
    from utils.exceptions import (
        SharePointExtractionError, AuthenticationError, SiteAccessError, 
        ContentExtractionError, ConfigurationError, RateLimitError
    )

logger = logging.getLogger(__name__)

def is_garbled(text: str, threshold: float = 0.2) -> bool:
    """
    Check if text appears to be garbled or corrupted.
    
    Args:
        text: Text to check
        threshold: Ratio of non-printable characters that indicates garbled text
        
    Returns:
        True if text appears garbled, False otherwise
    """
    if not text:
        return False
    
    import string
    import re
    
    # Strong signal: PDF glyph-name outputs like "/uni0041/uni0062..." or CID encodings
    if re.search(r"(?:/uni[0-9A-Fa-f]{4}|\\u[0-9A-Fa-f]{4}|cid[:\s]?[0-9]{2,})", text):
        return True

    # Replacement character indicates decode failures
    if text.count("\uFFFD") / max(len(text), 1) > 0.001:
        return True

    printable = set(string.printable)
    non_printable_count = sum(1 for c in text if c not in printable)
    ratio = non_printable_count / len(text)
    return ratio > threshold

class ContentEnhancementPipeline:
    """
    Universal content enhancement pipeline.
    
    Implements standardized flow:
    1. Native extraction (from extractor strategies)
    2. Quality assessment (empty/garbled detection)
    3. PDF conversion (via Graph API if needed)
    4. PDF extraction (PyPDF2 on converted PDF)
    5. OCR fallback (Mistral OCR if all else fails)
    """
    
    def __init__(self, config=None, access_token=None):
        """
        Initialize the enhancement pipeline.
        
        Args:
            config: Configuration object containing Mistral API key
            access_token: Microsoft Graph access token (required for PDF conversion)
        """
        self.config = config
        self.access_token = access_token
        
        # Initialize OCR worker using factory
        from ..ocr import OCRFactory
        
        ocr_config = {}
        if config:
            # Extract OCR-related config attributes
            for attr in ['ocr_type', 'mistral_api_key', 'mistral_ocr_url', 
                        'azure_document_intelligence_endpoint', 'azure_document_intelligence_key']:
                if hasattr(config, attr):
                    value = getattr(config, attr)
                    if value:  # Only include non-empty values
                        ocr_config[attr] = value
        
        self.ocr_worker = OCRFactory.get_best_available_worker(ocr_config)
        if not self.ocr_worker:
            logger.warning("No OCR workers available - OCR functionality will be disabled")
        else:
            # Wrap OCR worker with caching
            from src.utils.ocr_cache import CachedOCRWorker, OCRCache
            import tempfile
            import os
            
            # Use temporary directory for cache in test environments
            if os.getenv('PYTEST_CURRENT_TEST'):
                cache_dir = tempfile.mkdtemp(prefix='ocr_cache_')
            else:
                # Use environment variable if set, otherwise use default
                cache_dir = os.getenv('OCR_CACHE_DIR', '/tmp/ocr_cache')
            
            cache = OCRCache(cache_dir=cache_dir, enabled=True)  # Enable caching by default
            self.ocr_worker = CachedOCRWorker(self.ocr_worker, cache)
            logger.info(f"Enhancement pipeline using OCR worker: {self.ocr_worker.get_name()}")
        
        # Initialize rate-limited Graph API client for conversions
        if access_token:
            conversion_rate_config = RateLimitConfig(
                requests_per_second=3.0,  # Conservative rate for conversion API
                burst_size=5,
                failure_threshold=5,
                recovery_timeout=30.0
            )
            self.graph_client = RateLimitedClient("graph_conversion", conversion_rate_config)
            self.base_url = "https://graph.microsoft.com/v1.0"
            self.headers = {
                'Authorization': f'Bearer {access_token}',
                'Accept': 'application/pdf'
            }
        else:
            self.graph_client = None
    
    def update_access_token(self, new_token: str):
        """
        Update the access token and refresh headers.
        
        Args:
            new_token: New access token
        """
        self.access_token = new_token
        if self.graph_client:
            self.headers['Authorization'] = f'Bearer {new_token}'
            logger.info("Enhancement pipeline access token updated")
    
    def assess_content_quality(self, content: str) -> tuple[bool, str]:
        """
        Assess the quality of extracted content.
        
        Args:
            content: Extracted content to assess
            
        Returns:
            Tuple of (needs_enhancement, reason)
        """
        content_stripped = content.strip()
        
        if len(content_stripped) == 0:
            return True, "empty content"
        
        if is_garbled(content_stripped):
            return True, "garbled content"
        
        # Check for error messages from extractors that indicate failed extraction
        error_indicators = [
            "[Error extracting", "[Content not accessible", "[Unicode decode error",
            "requires Graph API conversion", "[DOCX content structure not recognized]",
            "[PDF extraction requires PyPDF2]", "[MSG extraction requires extract-msg]"
        ]
        
        if any(indicator in content for indicator in error_indicators):
            return True, "extraction error"
        
        return False, "good quality"
    
    def get_pdf_bytes_from_graph_api(self, site_id: str, item_id: str, file_path: Optional[str] = None) -> Optional[bytes]:
        """
        Get raw PDF bytes from Graph API conversion.
        
        Args:
            site_id: SharePoint site ID
            item_id: SharePoint item ID
            file_path: Optional file path for logging
            
        Returns:
            PDF bytes or None if failed
        """
        if not self.graph_client or not self.access_token:
            logger.error("Graph API client not available for PDF conversion")
            return None
        
        try:
            api_url = f"{self.base_url}/sites/{site_id}/drive/items/{item_id}/content?format=pdf"
            response = self.graph_client.get(api_url, headers=self.headers, timeout=120)
            
            if response.status_code == 200:
                logger.info(f"Successfully converted to PDF via Graph API: {file_path}")
                return response.content
            else:
                logger.warning(f"Failed to get PDF bytes: HTTP {response.status_code}")
                return None
                
        except Exception as e:
            error_msg = f"Error getting PDF bytes: {e}"
            logger.error(error_msg)
            raise ContentExtractionError(error_msg) from e
    
    def extract_pdf_content(self, pdf_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract content from PDF using PyPDF2.
        
        Args:
            pdf_content: PDF content as bytes
            file_path: Optional file path for logging
            
        Returns:
            Extracted text content
        """
        try:
            import PyPDF2
            from io import BytesIO
            
            pdf_reader = PyPDF2.PdfReader(BytesIO(pdf_content))
            text_content = []
            
            for page_num, page in enumerate(pdf_reader.pages):
                try:
                    page_text = page.extract_text()
                    if page_text and page_text.strip():
                        text_content.append(page_text.strip())
                except Exception as e:
                    logger.warning(f"Failed to extract page {page_num} from PDF {file_path}: {e}")
            
            result = '\n'.join(text_content).strip() if text_content else ""
            
            # Fix invalid escape characters for JSON serialization
            if result:
                result = result.replace('\\\\', '\\\\\\\\')
            
            return result
            
        except ImportError:
            logger.warning(f"PyPDF2 not installed - cannot extract PDF content: {file_path}")
            return "[PDF extraction requires PyPDF2 - install with: pip install PyPDF2]"
        except Exception as e:
            logger.error(f"Error extracting PDF content from {file_path}: {e}")
            return f"[Error extracting PDF content: {str(e)}]"
    
    def enhance_content(self, native_content: str, file_content: bytes, file_path: Optional[str],
                       file_type: str, site_id: Optional[str] = None, item_id: Optional[str] = None) -> str:
        """
        Universal content enhancement pipeline.
        
        Args:
            native_content: Content from native extraction
            file_content: Raw file content as bytes
            file_path: Optional file path for logging
            file_type: File type description (e.g., "DOCX file", "PDF file")
            site_id: SharePoint site ID for Graph API conversion
            item_id: SharePoint item ID for Graph API conversion
            
        Returns:
            Enhanced content or original if already good quality
        """
        # Step 1: Quality assessment
        needs_enhancement, reason = self.assess_content_quality(native_content)
        
        if not needs_enhancement:
            logger.info(f"Content quality is good for {file_type}: {file_path}")
            return native_content
        
        # Content needs enhancement
        logger.warning(f"Detected {reason} in {file_type}: {file_path} - applying universal enhancement")
        logger.info(f"Content preview (first 200 chars): {native_content.strip()[:200]}")
        
        if not self.ocr_worker:
            logger.warning(f"OCR worker not available for {file_type}: {file_path}")
            return f"[{reason.title()} - OCR worker not available]"
        
        try:
            # Step 2: PDF conversion and extraction (if not already PDF)
            if file_type != "PDF file":
                # Check if we can convert this file type to PDF via Graph API
                convertible_types = ["DOCX file", "XLSX file", "PPTX file", "DOC file", "XLS file", "PPT file", "text file", "MSG file"]
                
                if any(convertible_type in file_type for convertible_type in convertible_types):
                    if self.graph_client and site_id and item_id:
                        logger.info(f"Step 2a: Converting {file_type} to PDF via Graph API: {file_path}")
                        
                        # Get PDF bytes
                        pdf_bytes = self.get_pdf_bytes_from_graph_api(site_id, item_id, file_path)
                        if not pdf_bytes:
                            logger.error(f"Failed to get PDF bytes for {file_type}: {file_path}")
                            return f"[Graph API PDF conversion failed for {file_type} - no PDF bytes retrieved]"
                        
                        # Step 2b: Try PDF extraction on converted file
                        logger.info(f"Step 2b: Extracting from converted PDF: {file_path}")
                        pdf_extracted_content = self.extract_pdf_content(pdf_bytes, file_path)
                        
                        # Check if PDF extraction gave us good content
                        pdf_needs_enhancement, pdf_reason = self.assess_content_quality(pdf_extracted_content)
                        if not pdf_needs_enhancement:
                            logger.info(f"PDF extraction successful after conversion for {file_type}: {file_path}")
                            return pdf_extracted_content
                        else:
                            logger.warning(f"PDF extraction returned {pdf_reason} for {file_type}: {file_path} - proceeding to OCR")
                            # Continue to OCR step with the PDF bytes
                            file_content = pdf_bytes  # Use converted PDF for OCR
                    else:
                        logger.error(f"Cannot convert {file_type} without Graph API access: {file_path}")
                        logger.error(f"Missing parameters - graph_client: {bool(self.graph_client)}, site_id: {site_id}, item_id: {item_id}")
                        return f"[{file_type} with {reason} requires Graph API conversion - missing auth/IDs]"
                else:
                    # File type not convertible
                    logger.warning(f"File type {file_type} not convertible via Graph API: {file_path}")
                    return f"[{reason.title()} - {file_type} not supported for conversion or OCR]"
            
            # Step 3: OCR fallback (either original PDF or converted PDF)
            logger.info(f"Step 3: Applying OCR on {'converted ' if file_type != 'PDF file' else ''}PDF: {file_path}")
            
            ocr_failed = False
            try:
                ocr_result = self.ocr_worker.extract_text(file_content, Path(file_path) if file_path else None)
            except Exception as e:
                logger.error(f"OCR extraction failed for {file_type}: {file_path} - {e}")
                ocr_failed = True
                ocr_result = ""
            
            # Handle OCR results
            if ocr_result and not ocr_result.startswith("["):
                # OCR found content
                logger.info(f"OCR successful for {file_type}: {file_path}")
                return ocr_result
            elif not ocr_failed:
                # OCR succeeded but found no content (empty result)
                logger.info(f"OCR successful for {file_type} but no text found: {file_path}")
                return ""  # Return empty string instead of error message
            else:
                # OCR actually failed with exception
                logger.warning(f"OCR failed for {file_type}: {file_path}")
                return f"[OCR failed for {file_type}]"
                
        except Exception as e:
            error_msg = f"Content enhancement failed for {file_type}: {file_path} - {e}"
            logger.error(error_msg)
            raise ContentExtractionError(error_msg) from e