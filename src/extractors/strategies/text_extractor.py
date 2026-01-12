"""
Text file extractor strategy.
"""

import logging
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

class TextExtractor(BaseFileExtractor):
    """Extractor for plain text files."""
    
    def can_extract(self, file_extension: str, content_type: str) -> bool:
        """Check if this is a text file."""
        text_types = [
            'text/', 'application/json', 'application/xml', 'application/javascript',
            'application/typescript', 'application/css', 'application/html',
            'application/markdown', 'application/yaml', 'application/x-yaml'
        ]
        
        text_extensions = ['txt', 'md', 'json', 'xml', 'js', 'ts', 'css', 'html', 'yml', 'yaml']
        
        return (file_extension.lower() in text_extensions or 
                any(text_type in content_type.lower() for text_type in text_types))
    
    def extract_content(self, file_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract content from text files using UTF-8 decoding.
        
        Args:
            file_content: Raw file content as bytes
            file_path: Optional file path for logging
            
        Returns:
            Decoded text content
        """
        try:
            # Try UTF-8 first
            text = file_content.decode('utf-8', errors='ignore')
            logger.info(f"Extracted {len(text)} characters from text file: {file_path}")
            return text
            
        except UnicodeDecodeError as e:
            logger.error(f"Unicode decode error for {file_path}: {e}")
            return f"[Unicode decode error: {str(e)}]"
        except Exception as e:
            error_msg = f"Error extracting text content from {file_path}: {e}"
            logger.error(error_msg)
            raise ContentExtractionError(error_msg) from e
    
    def get_supported_extensions(self) -> List[str]:
        """Get supported file extensions."""
        return ['txt', 'md', 'json', 'xml', 'js', 'ts', 'css', 'html', 'yml', 'yaml']
    
    def get_supported_content_types(self) -> List[str]:
        """Get supported MIME content types."""
        return [
            'text/', 'application/json', 'application/xml', 'application/javascript',
            'application/typescript', 'application/css', 'application/html',
            'application/markdown', 'application/yaml', 'application/x-yaml'
        ]
    
    def requires_graph_api(self) -> bool:
        """Text files have native extraction, don't require Graph API."""
        return False
    
    def get_priority(self) -> int:
        """High priority for native format."""
        return 10