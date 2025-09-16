"""
XLSX file extractor strategy.
"""

import logging
import xml.etree.ElementTree as ET
import zipfile
from io import BytesIO
from typing import Optional, List

from .base_file_extractor import BaseFileExtractor

logger = logging.getLogger(__name__)

class XlsxExtractor(BaseFileExtractor):
    """Extractor for XLSX files using native XML parsing."""
    
    def can_extract(self, file_extension: str, content_type: str) -> bool:
        """Check if this is an XLSX file."""
        return (file_extension.lower() == 'xlsx' or 
                'spreadsheetml' in content_type.lower())
    
    def extract_content(self, file_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract text content from XLSX files using native XML parsing.
        
        Args:
            file_content: Raw file content as bytes
            file_path: Optional file path for logging
            
        Returns:
            Extracted text content
        """
        try:
            with zipfile.ZipFile(BytesIO(file_content), 'r') as zip_file:
                content_parts = []
                
                # Extract shared strings
                shared_strings = {}
                if 'xl/sharedStrings.xml' in zip_file.namelist():
                    xml_content = zip_file.read('xl/sharedStrings.xml')
                    root = ET.fromstring(xml_content)
                    for i, si in enumerate(root.findall('.//{http://schemas.openxmlformats.org/spreadsheetml/2006/main}si')):
                        text_elem = si.find('.//{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t')
                        if text_elem is not None:
                            shared_strings[i] = text_elem.text or ''
                
                # Extract worksheet data
                for file_name in zip_file.namelist():
                    if file_name.startswith('xl/worksheets/sheet') and file_name.endswith('.xml'):
                        xml_content = zip_file.read(file_name)
                        root = ET.fromstring(xml_content)
                        
                        worksheet_content = []
                        for cell in root.findall('.//{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c'):
                            cell_value = cell.find('.//{http://schemas.openxmlformats.org/spreadsheetml/2006/main}v')
                            if cell_value is not None:
                                cell_type = cell.get('t')
                                if cell_type == 's':  # Shared string
                                    try:
                                        if cell_value.text is not None:
                                            string_index = int(cell_value.text)
                                            worksheet_content.append(shared_strings.get(string_index, ''))
                                    except (ValueError, TypeError):
                                        pass
                                else:
                                    worksheet_content.append(cell_value.text or '')
                        
                        if worksheet_content:
                            sheet_name = file_name.replace('xl/worksheets/', '').replace('.xml', '')
                            content_parts.append(f"Sheet {sheet_name}: {' | '.join(worksheet_content)}")
                
                result = '\n'.join(content_parts)
                logger.info(f"Extracted {len(result)} characters from XLSX: {file_path}")
                return result
                
        except Exception as e:
            logger.error(f"Error extracting XLSX content from {file_path}: {e}")
            return f"[Error extracting XLSX content: {str(e)}]"
    
    def get_supported_extensions(self) -> List[str]:
        """Get supported file extensions."""
        return ['xlsx']
    
    def get_supported_content_types(self) -> List[str]:
        """Get supported MIME content types."""
        return ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet']
    
    def requires_graph_api(self) -> bool:
        """XLSX has native extraction, doesn't require Graph API."""
        return False
    
    def get_priority(self) -> int:
        """High priority for native format."""
        return 10