"""
Azure Document Intelligence OCR worker.
"""

import json
import time
import logging
from typing import Optional, Dict, Any
from pathlib import Path
import requests
import os
import threading

from ..base_worker import BaseOCRWorker
try:
    from ...utils.exceptions import ConfigurationError, ContentExtractionError, RateLimitError, OCRConfigurationError, OCRExtractionError
except ImportError:
    # Fallback for when running tests or direct execution
    import sys
    from pathlib import Path
    sys.path.append(str(Path(__file__).parent.parent.parent))
    from utils.exceptions import ConfigurationError, ContentExtractionError, RateLimitError, OCRConfigurationError, OCRExtractionError

logger = logging.getLogger(__name__)

class AzureOCRWorker(BaseOCRWorker):
    """OCR worker using Azure Document Intelligence."""
    
    def __init__(self, config: Dict[str, Any] = None):
        """
        Initialize Azure OCR worker.
        
        Args:
            config: Configuration dictionary
        """
        super().__init__(config)
        
        # Get configuration from environment or config
        self.endpoint = (
            self.config.get('azure_document_intelligence_endpoint') or 
            self.config.get('azure_endpoint') or 
            os.getenv('AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT')
        )
        self.api_key = (
            self.config.get('azure_document_intelligence_key') or 
            self.config.get('azure_api_key') or 
            os.getenv('AZURE_DOCUMENT_INTELLIGENCE_KEY')
        )
        
        # Validate required credentials
        if not self.endpoint:
            error_msg = "Azure Document Intelligence endpoint not found"
            logger.error(error_msg)
            raise OCRConfigurationError(error_msg)
        if not self.api_key:
            error_msg = "Azure Document Intelligence API key not found"
            logger.error(error_msg)
            raise OCRConfigurationError(error_msg)
        
        # API version for Document Intelligence
        self.api_version = self.config.get('api_version', '2023-07-31')
        
        # Timeout settings
        self.timeout = self.config.get('timeout', 60)
        self.max_retries = self.config.get('max_retries', 3)
        
        # Rate limiting settings
        self.rate_limit_delay = self.config.get('rate_limit_delay', 20)  # Default 20 seconds
        self.max_rate_limit_retries = self.config.get('max_rate_limit_retries', 5)
        self.rate_limit_backoff_multiplier = self.config.get('rate_limit_backoff_multiplier', 2.0)
        
        # Global rate limiting (class-level)
        self._last_request_time = 0
        self._min_request_interval = 1.0  # Minimum 1 second between requests
        self._rate_limit_lock = threading.Lock()
        
    def extract_text(self, file_content: bytes, file_path: Optional[Path] = None) -> str:
        """
        Extract text using Azure Document Intelligence.
        
        Args:
            file_content: Raw file bytes
            file_path: Optional file path for context
            
        Returns:
            Extracted text content
        """
        if not self.is_available():
            error_msg = "Azure Document Intelligence not properly configured"
            logger.error(error_msg)
            raise OCRConfigurationError(error_msg)
        
        try:
            # Start the document analysis
            operation_url = self._start_analysis(file_content)
            if not operation_url:
                logger.error("Failed to start Azure Document Intelligence analysis")
                return ""
            
            # Poll for results
            result = self._poll_for_results(operation_url)
            if not result:
                logger.error("Failed to get results from Azure Document Intelligence")
                return ""
            
            # Extract text from the result
            text_content = self._extract_text_from_result(result)
            
            logger.info(f"Azure OCR extracted {len(text_content)} characters")
            return text_content
            
        except Exception as e:
            error_msg = f"Azure OCR extraction failed: {e}"
            logger.error(error_msg)
            raise OCRExtractionError(error_msg) from e
    
    def _start_analysis(self, file_content: bytes) -> Optional[str]:
        """Start the document analysis and return operation URL."""
        
        # Construct the analyze URL
        analyze_url = f"{self.endpoint.rstrip('/')}/formrecognizer/documentModels/prebuilt-read:analyze"
        
        headers = {
            'Ocp-Apim-Subscription-Key': self.api_key,
            'Content-Type': 'application/octet-stream'
        }
        
        params = {
            'api-version': self.api_version
        }
        
        # Retry logic for rate limiting
        for attempt in range(self.max_retries):
            # Enforce rate limiting
            self._enforce_rate_limit()
            
            try:
                response = requests.post(
                    analyze_url,
                    headers=headers,
                    params=params,
                    data=file_content,
                    timeout=self.timeout
                )
                
                if response.status_code == 202:
                    # Analysis started successfully
                    operation_url = response.headers.get('Operation-Location')
                    logger.info(f"Started Azure analysis, operation URL: {operation_url}")
                    return operation_url
                elif response.status_code == 429:
                    # Rate limit hit
                    retry_after = self._extract_retry_after(response)
                    delay = retry_after or (self.rate_limit_delay * (self.rate_limit_backoff_multiplier ** attempt))
                    
                    warning_msg = f"Rate limit hit (attempt {attempt + 1}/{self.max_retries}), waiting {delay} seconds..."
                    logger.warning(warning_msg)
                    time.sleep(delay)
                    continue
                else:
                    logger.error(f"Azure analysis start failed: {response.status_code} - {response.text}")
                    return None
                    
            except requests.exceptions.RequestException as e:
                logger.error(f"Request error starting Azure analysis (attempt {attempt + 1}): {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(2 ** attempt)  # Exponential backoff
                    continue
                return None
        
        logger.error(f"Failed to start Azure analysis after {self.max_retries} attempts")
        return None
    
    def _enforce_rate_limit(self):
        """Enforce minimum interval between requests."""
        with self._rate_limit_lock:
            current_time = time.time()
            time_since_last = current_time - self._last_request_time
            if time_since_last < self._min_request_interval:
                sleep_time = self._min_request_interval - time_since_last
                logger.debug(f"Rate limiting: waiting {sleep_time:.2f} seconds between requests")
                time.sleep(sleep_time)
            self._last_request_time = time.time()
    
    def _poll_for_results(self, operation_url: str) -> Optional[Dict[str, Any]]:
        """Poll the operation URL for results."""
        
        headers = {
            'Ocp-Apim-Subscription-Key': self.api_key
        }
        
        max_wait_time = 300  # 5 minutes max
        poll_interval = 2    # Start with 2 seconds
        elapsed_time = 0
        rate_limit_retry_count = 0  # Track rate limit retries for this polling session
        
        while elapsed_time < max_wait_time:
            # Enforce rate limiting for polling requests
            self._enforce_rate_limit()
            
            try:
                response = requests.get(operation_url, headers=headers, timeout=self.timeout)
                
                if response.status_code == 200:
                    result = response.json()
                    status = result.get('status')
                    
                    if status == 'succeeded':
                        logger.info("Azure analysis completed successfully")
                        return result
                    elif status == 'failed':
                        error = result.get('error', {})
                        logger.error(f"Azure analysis failed: {error}")
                        return None
                    elif status in ['running', 'notStarted']:
                        # Continue polling
                        logger.debug(f"Azure analysis status: {status}, continuing to poll...")
                        time.sleep(poll_interval)
                        elapsed_time += poll_interval
                        
                        # Exponential backoff, max 10 seconds
                        poll_interval = min(poll_interval * 1.5, 10)
                    else:
                        logger.warning(f"Unknown Azure analysis status: {status}")
                        time.sleep(poll_interval)
                        elapsed_time += poll_interval
                        
                elif response.status_code == 429:
                    # Rate limit hit during polling
                    if rate_limit_retry_count >= self.max_rate_limit_retries:
                        error_msg = f"Rate limit exceeded during polling after {self.max_rate_limit_retries} retries"
                        logger.error(error_msg)
                        raise RateLimitError(error_msg)
                    
                    retry_after = self._extract_retry_after(response)
                    delay = retry_after or (self.rate_limit_delay * (self.rate_limit_backoff_multiplier ** rate_limit_retry_count))
                    
                    warning_msg = f"Rate limit hit during polling (retry {rate_limit_retry_count + 1}/{self.max_rate_limit_retries}), waiting {delay} seconds..."
                    logger.warning(warning_msg)
                    time.sleep(delay)
                    elapsed_time += delay
                    rate_limit_retry_count += 1
                    continue
                    
                else:
                    logger.error(f"Error polling Azure results: {response.status_code} - {response.text}")
                    return None
                    
            except requests.exceptions.RequestException as e:
                logger.error(f"Request error polling Azure results: {e}")
                return None
        
        logger.error("Azure analysis timed out")
        return None
    
    def _extract_text_from_result(self, result: Dict[str, Any]) -> str:
        """Extract text content from Azure Document Intelligence result."""
        
        try:
            # Get the analyze result
            analyze_result = result.get('analyzeResult', {})
            
            # Extract content from pages
            pages = analyze_result.get('pages', [])
            paragraphs = analyze_result.get('paragraphs', [])
            
            # Try to use paragraphs first for better structure
            if paragraphs:
                content_parts = []
                for paragraph in paragraphs:
                    content = paragraph.get('content', '').strip()
                    if content:
                        content_parts.append(content)
                
                if content_parts:
                    return '\n\n'.join(content_parts)
            
            # Fallback to extracting from lines in pages
            if pages:
                content_parts = []
                for page in pages:
                    lines = page.get('lines', [])
                    page_lines = []
                    
                    for line in lines:
                        content = line.get('content', '').strip()
                        if content:
                            page_lines.append(content)
                    
                    if page_lines:
                        content_parts.append('\n'.join(page_lines))
                
                if content_parts:
                    return '\n\n'.join(content_parts)
            
            # Last fallback - try to get content directly
            content = analyze_result.get('content', '')
            if content:
                return content.strip()
            
            logger.warning("No text content found in Azure Document Intelligence result")
            return ""
            
        except Exception as e:
            logger.error(f"Error extracting text from Azure result: {e}")
            return ""
    
    def is_available(self) -> bool:
        """Check if Azure Document Intelligence is properly configured."""
        return bool(self.endpoint and self.api_key)
    
    def _extract_retry_after(self, response: requests.Response) -> Optional[int]:
        """
        Extract retry-after delay from response headers or body.
        
        Args:
            response: HTTP response object
            
        Returns:
            Retry delay in seconds, or None if not found
        """
        # Check Retry-After header first
        retry_after_header = response.headers.get('Retry-After')
        if retry_after_header:
            try:
                return int(retry_after_header)
            except ValueError:
                pass
        
        # Check response body for retry information
        try:
            error_data = response.json()
            if isinstance(error_data, dict):
                # Look for retry information in error message
                error_msg = error_data.get('error', {}).get('message', '')
                if 'retry after' in error_msg.lower():
                    # Try to extract number from message like "retry after 18 seconds"
                    import re
                    match = re.search(r'retry after (\d+) seconds?', error_msg.lower())
                    if match:
                        return int(match.group(1))
        except (ValueError, KeyError):
            pass
        
        return None
    
    def get_name(self) -> str:
        """Get the name of the OCR worker."""
        return "Azure Document Intelligence Worker"