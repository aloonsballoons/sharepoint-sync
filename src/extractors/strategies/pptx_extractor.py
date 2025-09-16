"""
PPTX file extractor strategy.
"""

import logging
import xml.etree.ElementTree as ET
import zipfile
from io import BytesIO
from typing import Optional, List

from .base_file_extractor import BaseFileExtractor

logger = logging.getLogger(__name__)

class PptxExtractor(BaseFileExtractor):
    """Extractor for PPTX files using native XML parsing."""
    
    def can_extract(self, file_extension: str, content_type: str) -> bool:
        """Check if this is a PPTX file."""
        return (file_extension.lower() == 'pptx' or 
                'presentationml' in content_type.lower())
    
    def extract_content(self, file_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract text content from PPTX files using native XML parsing.
        
        Args:
            file_content: Raw file content as bytes
            file_path: Optional file path for logging
            
        Returns:
            Extracted text content
        """
        try:
            with zipfile.ZipFile(BytesIO(file_content), 'r') as zip_file:
                content_parts = []
                
                # Define PowerPoint XML namespaces
                namespaces = {
                    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
                    'p': 'http://schemas.openxmlformats.org/presentationml/2006/main'
                }
                
                # Extract slide content
                for file_name in zip_file.namelist():
                    if file_name.startswith('ppt/slides/slide') and file_name.endswith('.xml'):
                        xml_content = zip_file.read(file_name)
                        root = ET.fromstring(xml_content)
                        
                        slide_text = self._extract_slide_text(root, namespaces)
                        if slide_text.strip():
                            slide_name = file_name.replace('ppt/slides/', '').replace('.xml', '')
                            content_parts.append(f"Slide {slide_name}:\n{slide_text}")
                
                result = '\n\n'.join(content_parts)
                
                # Clean up excessive whitespace while preserving structure
                result = self._clean_pptx_text(result)
                
                logger.info(f"Extracted {len(result)} characters from PPTX: {file_path}")
                return result
                
        except Exception as e:
            logger.error(f"Error extracting PPTX content from {file_path}: {e}")
            return f"[Error extracting PPTX content: {str(e)}]"
    
    def _extract_slide_text(self, slide_root, namespaces):
        """Extract text from a slide, preserving structure."""
        text_parts = []
        
        # Find all text boxes and shapes
        for text_body in slide_root.findall('.//a:txBody', namespaces):
            text_box_content = self._extract_text_box(text_body, namespaces)
            if text_box_content.strip():
                text_parts.append(text_box_content.strip())
        
        # Also check for direct text elements (fallback)
        if not text_parts:
            for text_elem in slide_root.findall('.//a:t', namespaces):
                if text_elem.text and text_elem.text.strip():
                    text_parts.append(text_elem.text.strip())
        
        return '\n'.join(text_parts)
    
    def _extract_text_box(self, text_body, namespaces):
        """Extract text from a text box, preserving paragraph structure."""
        paragraphs = []
        
        # Find all paragraphs in the text box
        for para in text_body.findall('.//a:p', namespaces):
            para_text = self._extract_paragraph_text(para, namespaces)
            if para_text.strip():
                paragraphs.append(para_text.strip())
        
        return '\n'.join(paragraphs)
    
    def _extract_paragraph_text(self, paragraph, namespaces):
        """Extract text from a paragraph, preserving word spacing."""
        text_parts = []
        
        # Find all text runs in the paragraph
        for run in paragraph.findall('.//a:r', namespaces):
            run_text = self._extract_run_text(run, namespaces)
            if run_text:
                text_parts.append(run_text)
        
        # Join text parts with spaces (preserving word boundaries)
        return ' '.join(text_parts)
    
    def _extract_run_text(self, run, namespaces):
        """Extract text from a run element."""
        text_parts = []
        
        # Find all text elements in the run
        for text_elem in run.findall('.//a:t', namespaces):
            if text_elem.text:
                text_parts.append(text_elem.text)
        
        # Join text parts (no spaces between text elements in same run)
        return ''.join(text_parts)
    
    def _clean_pptx_text(self, text):
        """Clean up PPTX text while preserving structure."""
        import re
        
        # Replace multiple spaces with single space
        text = re.sub(r' +', ' ', text)
        
        # Replace multiple newlines with double newlines (slide breaks)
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
        return ['pptx']
    
    def get_supported_content_types(self) -> List[str]:
        """Get supported MIME content types."""
        return ['application/vnd.openxmlformats-officedocument.presentationml.presentation']
    
    def requires_graph_api(self) -> bool:
        """PPTX has native extraction, doesn't require Graph API."""
        return False
    
    def get_priority(self) -> int:
        """High priority for native format."""
        return 10