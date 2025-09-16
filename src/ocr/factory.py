"""
OCR Factory for creating and managing OCR workers.
"""

import os
import logging
from typing import Optional, Dict, Any, Type
from pathlib import Path

from .base_worker import BaseOCRWorker
from .workers.mistral_worker import MistralOCRWorker
from .workers.azure_worker import AzureOCRWorker
try:
    from ..utils.exceptions import ConfigurationError, ContentExtractionError, OCRConfigurationError
except ImportError:
    # Fallback for when running tests or direct execution
    import sys
    from pathlib import Path
    sys.path.append(str(Path(__file__).parent.parent))
    from utils.exceptions import ConfigurationError, ContentExtractionError, OCRConfigurationError

logger = logging.getLogger(__name__)

class OCRFactory:
    """Factory class for creating OCR workers."""
    
    # Registry of available OCR workers
    _workers: Dict[str, Type[BaseOCRWorker]] = {
        'mistral': MistralOCRWorker,
        'azure': AzureOCRWorker,
    }
    
    @classmethod
    def create_ocr_worker(cls, ocr_type: str = None, config: Dict[str, Any] = None) -> Optional[BaseOCRWorker]:
        """
        Create an OCR worker of the specified type.
        
        Args:
            ocr_type: Type of OCR worker ('mistral', 'azure', etc.)
            config: Configuration dictionary
            
        Returns:
            OCR worker instance or None if creation failed
        """
        config = config or {}
        
        # Get OCR type from config or environment if not specified
        if not ocr_type:
            ocr_type = config.get('ocr_type') or os.getenv('OCR_TYPE', 'mistral')
        
        ocr_type = ocr_type.lower()
        
        if ocr_type not in cls._workers:
            error_msg = f"Unknown OCR type: {ocr_type}. Available types: {list(cls._workers.keys())}"
            logger.error(error_msg)
            return None
        
        worker_class = cls._workers[ocr_type]
        
        try:
            # Create worker based on type
            if ocr_type == 'mistral':
                return cls._create_mistral_worker(config)
            elif ocr_type == 'azure':
                return cls._create_azure_worker(config)
            else:
                # Generic creation for other workers
                return worker_class(config=config)
                
        except Exception as e:
            error_msg = f"Failed to create {ocr_type} OCR worker: {e}"
            logger.error(error_msg)
            return None
    
    @classmethod
    def _create_mistral_worker(cls, config: Dict[str, Any]) -> Optional[MistralOCRWorker]:
        """Create a Mistral OCR worker."""
        try:
            api_key = config.get('mistral_api_key') or os.getenv('MISTRAL_API_KEY')
            if not api_key:
                error_msg = "Mistral API key not found. Set MISTRAL_API_KEY environment variable or provide in config."
                logger.error(error_msg)
                return None
            
            logger.debug("Creating Mistral OCR worker")
            return MistralOCRWorker(api_key=api_key, config=config)
        except Exception as e:
            error_msg = f"Failed to create Mistral OCR worker: {e}"
            logger.error(error_msg)
            raise OCRConfigurationError(error_msg)
    
    @classmethod
    def _create_azure_worker(cls, config: Dict[str, Any]) -> Optional[AzureOCRWorker]:
        """Create an Azure Document Intelligence OCR worker."""
        try:
            endpoint = (config.get('azure_document_intelligence_endpoint') or 
                       config.get('azure_endpoint') or 
                       os.getenv('AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT'))
            api_key = (config.get('azure_document_intelligence_key') or 
                      config.get('azure_api_key') or 
                      os.getenv('AZURE_DOCUMENT_INTELLIGENCE_KEY'))
            
            if not endpoint or not api_key:
                error_msg = "Azure Document Intelligence endpoint and key required. Set AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT and AZURE_DOCUMENT_INTELLIGENCE_KEY environment variables or provide in config."
                logger.error(error_msg)
                return None
            
            logger.debug("Creating Azure Document Intelligence OCR worker")
            return AzureOCRWorker(config=config)
        except Exception as e:
            error_msg = f"Failed to create Azure OCR worker: {e}"
            logger.error(error_msg)
            raise OCRConfigurationError(error_msg)
    
    @classmethod
    def get_available_workers(cls) -> Dict[str, bool]:
        """
        Get a list of available OCR workers and their availability status.
        
        Returns:
            Dictionary mapping worker names to availability status
        """
        available = {}
        
        for worker_type in cls._workers:
            try:
                worker = cls.create_ocr_worker(worker_type)
                available[worker_type] = worker is not None and worker.is_available()
                logger.debug(f"Worker {worker_type} availability: {available[worker_type]}")
            except Exception as e:
                error_msg = f"Error checking availability for {worker_type}: {e}"
                logger.error(error_msg)
                available[worker_type] = False
        
        return available
    
    @classmethod
    def get_best_available_worker(cls, config: Dict[str, Any] = None) -> Optional[BaseOCRWorker]:
        """
        Get the best available OCR worker based on configuration and availability.
        
        Args:
            config: Configuration dictionary
            
        Returns:
            Best available OCR worker or None if none are available
        """
        config = config or {}
        
        logger.info(f"Getting best OCR worker with config: {list(config.keys())}")
        
        # Check if a specific OCR type is requested
        preferred_type = config.get('ocr_type') or os.getenv('OCR_TYPE')
        logger.debug(f"Preferred OCR type: {preferred_type}")
        
        if preferred_type:
            worker = cls.create_ocr_worker(preferred_type, config)
            if worker and worker.is_available():
                logger.info(f"Using preferred OCR worker: {worker.get_name()}")
                return worker
            else:
                warning_msg = f"Preferred OCR worker {preferred_type} is not available"
                logger.warning(warning_msg)
                # Log why it's not available
                if worker:
                    warning_msg = f"Worker created but not available: {worker.get_name()}"
                    logger.warning(warning_msg)
                else:
                    warning_msg = f"Failed to create {preferred_type} worker"
                    logger.warning(warning_msg)
        
        # Try workers in order of preference
        preference_order = ['azure', 'mistral']
        
        for worker_type in preference_order:
            try:
                worker = cls.create_ocr_worker(worker_type, config)
                if worker and worker.is_available():
                    logger.info(f"Using available OCR worker: {worker.get_name()}")
                    return worker
                else:
                    logger.debug(f"{worker_type} worker not available")
            except Exception as e:
                error_msg = f"Failed to create {worker_type} worker: {e}"
                logger.error(error_msg)
        
        error_msg = "No OCR workers are available"
        logger.error(error_msg)
        return None