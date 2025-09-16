"""
OCR workers package.

Contains implementations for different OCR service providers.
"""

from .mistral_worker import MistralOCRWorker
from .azure_worker import AzureOCRWorker

__all__ = ['MistralOCRWorker', 'AzureOCRWorker']