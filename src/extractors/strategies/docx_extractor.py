"""
DOCX file extractor strategy.
"""

import logging
import xml.etree.ElementTree as ET
import zipfile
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

class DocxExtractor(BaseFileExtractor):
    """Extractor for DOCX files using native XML parsing."""
    
    def can_extract(self, file_extension: str, content_type: str) -> bool:
        """Check if this is a DOCX file."""
        return (file_extension.lower() == 'docx' or 
                'wordprocessingml' in content_type.lower())
    
    def extract_content(self, file_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract text content from DOCX files using native XML parsing.
        
        Args:
            file_content: Raw file content as bytes
            file_path: Optional file path for logging
            
        Returns:
            Extracted text content
        """
        try:
            # DOCX files are ZIP archives containing XML
            with zipfile.ZipFile(BytesIO(file_content), 'r') as zip_file:
                # The main document is in word/document.xml
                if 'word/document.xml' not in zip_file.namelist():
                    return "[DOCX content structure not recognized]"
                
                xml_content = zip_file.read('word/document.xml')
                root = ET.fromstring(xml_content)
                
                # Define Word XML namespaces
                namespaces = {
                    'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
                }
                
                # Extract text properly by processing paragraphs and runs
                paragraphs = []
                
                # Find all paragraphs
                for para in root.findall('.//w:p', namespaces):
                    para_text = self._extract_paragraph_text(para, namespaces)
                    if para_text.strip():
                        paragraphs.append(para_text.strip())
                
                # Join paragraphs with proper spacing
                result = '\n\n'.join(paragraphs)
                
                # Clean up excessive whitespace while preserving structure
                result = self._clean_docx_text(result)
                
                logger.info(f"Extracted {len(result)} characters from DOCX: {file_path}")
                return result
                    
        except Exception as e:
            error_msg = f"Error extracting DOCX content from {file_path}: {e}"
            logger.error(error_msg)
            raise ContentExtractionError(error_msg) from e
    
    def _extract_paragraph_text(self, paragraph, namespaces):
        """Extract text from a paragraph element, preserving word spacing."""
        text_parts = []
        
        # Find all text runs in the paragraph
        for run in paragraph.findall('.//w:r', namespaces):
            run_text = self._extract_run_text(run, namespaces)
            if run_text:
                text_parts.append(run_text)
        
        # Join text parts with spaces (preserving word boundaries)
        return ' '.join(text_parts)
    
    def _extract_run_text(self, run, namespaces):
        """Extract text from a run element."""
        text_parts = []
        
        # Find all text elements in the run
        for text_elem in run.findall('.//w:t', namespaces):
            if text_elem.text:
                text_parts.append(text_elem.text)
        
        # Join text parts (no spaces between text elements in same run)
        return ''.join(text_parts)
    
    def _clean_docx_text(self, text):
        """Clean up DOCX text while preserving structure."""
        import re
        
        # Replace multiple spaces with single space
        text = re.sub(r' +', ' ', text)
        
        # Replace multiple newlines with double newlines (paragraph breaks)
        text = re.sub(r'\n\s*\n\s*\n+', '\n\n', text)
        
        # Clean up leading/trailing whitespace on each line
        lines = text.split('\n')
        cleaned_lines = [line.strip() for line in lines]
        
        # Remove empty lines at the beginning and end
        while cleaned_lines and not cleaned_lines[0]:
            cleaned_lines.pop(0)
        while cleaned_lines and not cleaned_lines[-1]:
            cleaned_lines.pop()
        
        return '\n'.join(cleaned_lines)
    
    def get_supported_extensions(self) -> List[str]:
        """Get supported file extensions."""
        return ['docx']
    
    def get_supported_content_types(self) -> List[str]:
        """Get supported MIME content types."""
        return ['application/vnd.openxmlformats-officedocument.wordprocessingml.document']
    
    def requires_graph_api(self) -> bool:
        """DOCX has native extraction, doesn't require Graph API."""
        return False
    
    def get_priority(self) -> int:
        """High priority for native format."""
        return 10