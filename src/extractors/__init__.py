"""
Document extraction modules for SharePoint pipeline.
"""

import logging

# Configure logging for extractors module
logger = logging.getLogger(__name__)

def setup_extractors_logging(level=logging.INFO):
    """
    Set up logging for the extractors module.
    
    Args:
        level: Logging level (default: INFO)
    """
    logging.getLogger('src.extractors').setLevel(level)
    logger.info(f"Extractors module logging configured at level: {level}")

from .sharepoint_extractor import SharePointExtractor
from .content_extractor import ContentExtractor

from .enhancement_pipeline import ContentEnhancementPipeline

# Strategy extractors
from .strategies.base_file_extractor import BaseFileExtractor
from .strategies.docx_extractor import DocxExtractor
from .strategies.xlsx_extractor import XlsxExtractor
from .strategies.pptx_extractor import PptxExtractor
from .strategies.pdf_extractor import PdfExtractor
from .strategies.text_extractor import TextExtractor
from .strategies.msg_extractor import MsgExtractor
from .strategies.legacy_office_extractor import LegacyOfficeExtractor

__all__ = [
    "SharePointExtractor", 
    "ContentExtractor",
    "ContentEnhancementPipeline",
    "BaseFileExtractor",
    "DocxExtractor",
    "XlsxExtractor", 
    "PptxExtractor",
    "PdfExtractor",
    "TextExtractor",
    "MsgExtractor",
    "LegacyOfficeExtractor",
    "setup_extractors_logging"
] 