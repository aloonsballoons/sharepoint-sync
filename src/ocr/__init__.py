"""
OCR (Optical Character Recognition) module.

This module provides a unified interface for different OCR services and workers.
It includes support for multiple OCR providers like Mistral OCR and Azure Document Intelligence.
"""

import logging
from .factory import OCRFactory
from .base_worker import BaseOCRWorker

# Configure logging for the OCR module
logger = logging.getLogger(__name__)

def setup_ocr_logging(level=logging.INFO):
    """
    Set up logging for the OCR module.
    
    Args:
        level: Logging level (default: INFO)
    """
    logging.getLogger('src.ocr').setLevel(level)
    logger.info(f"OCR module logging configured at level: {level}")

__all__ = ['OCRFactory', 'BaseOCRWorker', 'setup_ocr_logging']