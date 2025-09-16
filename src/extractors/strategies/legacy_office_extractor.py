"""
Legacy Office file extractor strategy (DOC, XLS, PPT).
"""

import logging
from typing import Optional, List

from .base_file_extractor import BaseFileExtractor

logger = logging.getLogger(__name__)

class LegacyOfficeExtractor(BaseFileExtractor):
    """Extractor for legacy Office files (DOC, XLS, PPT) via Graph API conversion."""
    
    def can_extract(self, file_extension: str, content_type: str) -> bool:
        """Check if this is a legacy Office file."""
        legacy_extensions = ['doc', 'xls', 'ppt']
        return file_extension.lower() in legacy_extensions
    
    def extract_content(self, file_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract content from legacy Office files.
        
        This extractor doesn't do actual extraction - it indicates that
        Graph API conversion is required. The actual conversion happens
        in the enhancement pipeline.
        
        Args:
            file_content: Raw file content as bytes
            file_path: Optional file path for logging
            
        Returns:
            Placeholder indicating Graph API conversion is needed
        """
        file_extension = file_path.split('.')[-1].lower() if file_path and '.' in file_path else 'unknown'
        logger.info(f"Legacy {file_extension.upper()} file requires Graph API conversion: {file_path}")
        return f"[{file_extension.upper()} file requires Graph API conversion - site_id and item_id needed]"
    
    def get_supported_extensions(self) -> List[str]:
        """Get supported file extensions."""
        return ['doc', 'xls', 'ppt']
    
    def get_supported_content_types(self) -> List[str]:
        """Get supported MIME content types."""
        return [
            'application/msword',
            'application/vnd.ms-excel',
            'application/vnd.ms-powerpoint'
        ]
    
    def requires_graph_api(self) -> bool:
        """Legacy Office files require Graph API conversion."""
        return True
    
    def get_priority(self) -> int:
        """Lower priority since requires Graph API conversion."""
        return 40