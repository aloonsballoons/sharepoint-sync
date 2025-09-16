"""
Refactored content extraction using Strategy pattern and Universal enhancement pipeline.

This replaces the monolithic ContentExtractor with a clean architecture:
- Strategy pattern for file type-specific extraction
- Universal enhancement pipeline for quality improvement
- Separation of concerns for better maintainability
"""

import logging
from typing import Optional, List, Dict, Any
from pathlib import Path
import sys

# Strategy imports
from .strategies.base_file_extractor import BaseFileExtractor
from .strategies.docx_extractor import DocxExtractor
from .strategies.xlsx_extractor import XlsxExtractor
from .strategies.pptx_extractor import PptxExtractor
from .strategies.pdf_extractor import PdfExtractor
from .strategies.text_extractor import TextExtractor
from .strategies.msg_extractor import MsgExtractor
from .strategies.legacy_office_extractor import LegacyOfficeExtractor
from .strategies.zip_extractor import ZipExtractor

# Enhancement pipeline
from .enhancement_pipeline import ContentEnhancementPipeline
try:
    from ..utils.exceptions import (
        SharePointExtractionError, AuthenticationError, SiteAccessError, 
        ContentExtractionError, ConfigurationError, RateLimitError
    )
except ImportError:
    # Fallback for when running tests or direct execution
    import sys
    from pathlib import Path
    sys.path.append(str(Path(__file__).parent.parent))
    from utils.exceptions import (
        SharePointExtractionError, AuthenticationError, SiteAccessError, 
        ContentExtractionError, ConfigurationError, RateLimitError
    )

logger = logging.getLogger(__name__)

class ContentExtractor:
    """
    Advanced content extractor using Strategy pattern and Universal enhancement pipeline.
    
    Architecture:
    1. Strategy pattern for file type-specific extraction (clean file type handling)
    2. Universal enhancement pipeline (standardized PDF → OCR flow)
    3. Separation of native extraction from content enhancement
    
    Features:
    - Automatic extractor selection based on file type
    - Quality assessment and enhancement
    - Graph API conversion for legacy files
    - OCR fallback for garbled content
    - Rate limiting and error handling
    """
    
    def __init__(self, config=None, access_token=None):
        """
        Initialize the content extractor with strategy pattern.
        
        Args:
            config: Configuration object containing Mistral API key
            access_token: Microsoft Graph access token (required for legacy file conversion)
        """
        self.config = config
        self.access_token = access_token
        
        # Initialize enhancement pipeline
        self.enhancement_pipeline = ContentEnhancementPipeline(config=config, access_token=access_token)
        
        # Initialize extraction strategies
        self.extractors: List[BaseFileExtractor] = [
            DocxExtractor(),
            XlsxExtractor(), 
            PptxExtractor(),
            PdfExtractor(),
            TextExtractor(),
            MsgExtractor(),
            ZipExtractor(content_extractor=self),  # Pass self reference for recursive extraction
            LegacyOfficeExtractor()  # Lowest priority - requires Graph API
        ]
        
        # Sort by priority (lower numbers = higher priority)
        self.extractors.sort(key=lambda x: x.get_priority())
        
        logger.info(f"Initialized ContentExtractor with {len(self.extractors)} extraction strategies")
    
    def find_extractor(self, file_extension: str, content_type: str) -> Optional[BaseFileExtractor]:
        """
        Find the appropriate extractor strategy for the file type.
        
        Args:
            file_extension: File extension (without dot)
            content_type: MIME content type
            
        Returns:
            Appropriate extractor or None if not supported
        """
        for extractor in self.extractors:
            if extractor.can_extract(file_extension, content_type):
                logger.debug(f"Selected {extractor.__class__.__name__} for {file_extension}/{content_type}")
                return extractor
        
        logger.warning(f"No extractor found for {file_extension}/{content_type}")
        return None
    
    def get_content_by_type(self, file_content: bytes, content_type: str, 
                          file_extension: str, file_path: Optional[str] = None,
                          site_id: Optional[str] = None, item_id: Optional[str] = None) -> str:
        """
        Extract content based on file type using strategy pattern and enhancement pipeline.
        
        Args:
            file_content: Raw file content as bytes
            content_type: MIME content type
            file_extension: File extension (without dot)
            file_path: Optional file path for logging
            site_id: SharePoint site ID (for Graph API conversion)
            item_id: SharePoint item ID (for Graph API conversion)
            
        Returns:
            Extracted and enhanced content or description if extraction not supported
        """
        file_size = len(file_content)
        
        # Handle image files and other unsupported types early
        image_extensions = ['png', 'jpg', 'jpeg', 'tiff', 'bmp', 'gif', 'ico', 'svg']
        if file_extension.lower() in image_extensions:
            logger.info(f"Skipping image file: {file_path}")
            return f"[Binary file - {file_extension.upper()} format - {file_size} bytes - Content extraction not supported]"
        
        # Find appropriate extractor
        extractor = self.find_extractor(file_extension, content_type)
        if not extractor:
            logger.warning(f"File type not supported for extraction: {file_path} (Content-Type: {content_type}, Extension: {file_extension})")
            return f"[Binary file - {content_type} - {file_size} bytes - Content type not supported for extraction]"
        
        # Step 1: Native extraction
        logger.info(f"Extracting content using {extractor.__class__.__name__}: {file_path}")
        native_content = extractor.extract_content(file_content, file_path)
        
        # Determine file type for enhancement pipeline
        file_type = f"{file_extension.upper()} file"
        if file_extension.lower() == 'pdf':
            file_type = "PDF file"  # Special case for PDF
        
        # Step 2: Enhancement pipeline (quality assessment + PDF conversion + OCR)
        enhanced_content = self.enhancement_pipeline.enhance_content(
            native_content=native_content,
            file_content=file_content,
            file_path=file_path,
            file_type=file_type,
            site_id=site_id,
            item_id=item_id
        )
        
        logger.info(f"Content extraction complete for {file_path}: {len(enhanced_content)} characters")
        return enhanced_content
    
    def get_extraction_stats(self) -> Dict[str, Any]:
        """
        Get statistics about available extractors.
        
        Returns:
            Dictionary with extractor statistics
        """
        stats = {
            'total_extractors': len(self.extractors),
            'extractors': []
        }
        
        for extractor in self.extractors:
            extractor_info = {
                'name': extractor.__class__.__name__,
                'priority': extractor.get_priority(),
                'requires_graph_api': extractor.requires_graph_api(),
                'supported_extensions': extractor.get_supported_extensions(),
                'supported_content_types': extractor.get_supported_content_types()
            }
            stats['extractors'].append(extractor_info)
        
        return stats
    
    def get_rate_limit_stats(self) -> Dict[str, Any]:
        """Get rate limiting statistics from the enhancement pipeline."""
        if hasattr(self.enhancement_pipeline, 'graph_client') and self.enhancement_pipeline.graph_client:
            return self.enhancement_pipeline.graph_client.get_stats()
        return {"message": "No rate limiting stats available"}
