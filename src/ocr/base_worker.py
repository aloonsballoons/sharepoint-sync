"""
Abstract base class for OCR workers.
"""

import logging
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
from pathlib import Path

try:
    from ..utils.exceptions import ConfigurationError, ContentExtractionError, OCRConfigurationError, OCRExtractionError
except ImportError:
    # Fallback for when running tests or direct execution
    import sys
    from pathlib import Path
    sys.path.append(str(Path(__file__).parent.parent))
    from utils.exceptions import ConfigurationError, ContentExtractionError, OCRConfigurationError, OCRExtractionError

logger = logging.getLogger(__name__)

class BaseOCRWorker(ABC):
    """Abstract base class for OCR workers."""
    
    def __init__(self, config: Dict[str, Any] = None):
        """
        Initialize the OCR worker.
        
        Args:
            config: Configuration dictionary for the OCR worker
            
        Raises:
            OCRConfigurationError: If configuration is invalid
        """
        try:
            self.config = config or {}
            logger.debug(f"Initializing {self.__class__.__name__} with config keys: {list(self.config.keys())}")
        except Exception as e:
            error_msg = f"Failed to initialize {self.__class__.__name__}: {e}"
            logger.error(error_msg)
            raise OCRConfigurationError(f"Failed to initialize OCR worker: {e}")
    
    @abstractmethod
    def extract_text(self, file_content: bytes, file_path: Optional[Path] = None) -> str:
        """
        Extract text from file content using OCR.
        
        Args:
            file_content: Raw file bytes
            file_path: Optional file path for context
            
        Returns:
            Extracted text content
        """
        pass
    
    @abstractmethod
    def is_available(self) -> bool:
        """
        Check if the OCR worker is available and configured properly.
        
        Returns:
            True if the worker can be used, False otherwise
        """
        pass
    
    @abstractmethod
    def get_name(self) -> str:
        """
        Get the name of the OCR worker.
        
        Returns:
            Name of the OCR worker
        """
        pass
    
    def cleanup(self):
        """
        Clean up any resources used by the OCR worker.
        Optional to override.
        """
        try:
            logger.debug(f"Cleaning up {self.__class__.__name__}")
        except Exception as e:
            logger.warning(f"Error during cleanup of {self.__class__.__name__}: {e}")