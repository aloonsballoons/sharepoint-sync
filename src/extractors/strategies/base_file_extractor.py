"""
Base file extractor interface using Strategy pattern.
"""

import logging
from abc import ABC, abstractmethod
from typing import Optional, List
try:
    from ...utils.exceptions import ContentExtractionError
except ImportError:
    # Fallback for when running tests or direct execution
    import sys
    from pathlib import Path
    sys.path.append(str(Path(__file__).parent.parent.parent))
    from utils.exceptions import ContentExtractionError

logger = logging.getLogger(__name__)

class BaseFileExtractor(ABC):
    """
    Abstract base class for file content extractors.
    
    Each file type (DOCX, PDF, etc.) implements this interface
    to provide native extraction capabilities.
    """
    
    @abstractmethod
    def can_extract(self, file_extension: str, content_type: str) -> bool:
        """
        Check if this extractor can handle the given file type.
        
        Args:
            file_extension: File extension (e.g., 'pdf', 'docx')
            content_type: MIME content type
            
        Returns:
            True if this extractor can handle the file type
        """
        pass
    
    @abstractmethod
    def extract_content(self, file_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract raw text content from the file.
        
        Args:
            file_content: Raw file content as bytes
            file_path: Optional file path for logging
            
        Returns:
            Extracted text content (may be empty or garbled)
        """
        pass
    
    @abstractmethod
    def get_supported_extensions(self) -> List[str]:
        """
        Get list of supported file extensions.
        
        Returns:
            List of supported extensions (without dots)
        """
        pass
    
    @abstractmethod
    def get_supported_content_types(self) -> List[str]:
        """
        Get list of supported MIME content types.
        
        Returns:
            List of supported content type patterns
        """
        pass
    
    @abstractmethod
    def requires_graph_api(self) -> bool:
        """
        Check if this extractor requires Graph API conversion.
        
        Returns:
            True if Graph API is needed for extraction
        """
        pass
    
    def get_priority(self) -> int:
        """
        Get the priority of this extractor (lower = higher priority).
        
        Returns:
            Priority value (0-100, where 0 is highest priority)
        """
        return 50  # Default medium priority