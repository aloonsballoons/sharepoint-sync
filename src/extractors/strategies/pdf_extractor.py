"""
PDF file extractor strategy.
"""

import logging
from io import BytesIO
from typing import Optional, List

from .base_file_extractor import BaseFileExtractor
try:
    from ...utils.exceptions import ContentExtractionError
except ImportError:
    # Fallback for when running tests or direct execution
    import sys
    from pathlib import Path
    sys.path.append(str(Path(__file__).parent.parent.parent))
    from utils.exceptions import ContentExtractionError

logger = logging.getLogger(__name__)

class PdfExtractor(BaseFileExtractor):
    """Extractor for PDF files using PyPDF2."""
    
    def can_extract(self, file_extension: str, content_type: str) -> bool:
        """Check if this is a PDF file."""
        return (file_extension.lower() == 'pdf' or 
                'application/pdf' in content_type.lower())
    
    def extract_content(self, file_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract text content from PDF files using PyPDF2.
        
        Args:
            file_content: Raw file content as bytes
            file_path: Optional file path for logging
            
        Returns:
            Extracted text content (may trigger OCR if garbled)
        """
        try:
            import PyPDF2
            
            # Also handle PDF files that don't start with %PDF magic bytes
            # but have PDF content-type or extension
            if not file_content.startswith(b'%PDF'):
                logger.warning(f"PDF file without standard magic bytes: {file_path}")
            
            pdf_reader = PyPDF2.PdfReader(BytesIO(file_content))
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
            
            logger.info(f"Extracted {len(result)} characters from PDF: {file_path}")
            return result
            
        except ImportError:
            logger.warning(f"PyPDF2 not installed - cannot extract PDF content: {file_path}")
            return "[PDF extraction requires PyPDF2 - install with: pip install PyPDF2]"
        except Exception as e:
            error_msg = f"Error extracting PDF content from {file_path}: {e}"
            logger.error(error_msg)
            raise ContentExtractionError(error_msg) from e
    
    def get_supported_extensions(self) -> List[str]:
        """Get supported file extensions."""
        return ['pdf']
    
    def get_supported_content_types(self) -> List[str]:
        """Get supported MIME content types."""
        return ['application/pdf']
    
    def requires_graph_api(self) -> bool:
        """PDF has native extraction, doesn't require Graph API."""
        return False
    
    def get_priority(self) -> int:
        """High priority for native format."""
        return 10