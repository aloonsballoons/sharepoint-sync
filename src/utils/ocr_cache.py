"""
OCR caching utility to reduce API calls and improve performance.

This module provides content-based caching for OCR results to avoid
repeated API calls for identical file content.
"""

import hashlib
import json
import logging
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
import os

logger = logging.getLogger(__name__)

class OCRCache:
    """Content-based cache for OCR results to reduce API calls."""
    
    def __init__(self, cache_dir: str = "/app/cache/ocr", 
                 max_age_days: int = 30, 
                 enabled: bool = True):
        """
        Initialize OCR cache.
        
        Args:
            cache_dir: Directory to store cache files
            max_age_days: Maximum age of cache entries in days
            enabled: Whether caching is enabled
        """
        self.cache_dir = Path(cache_dir)
        self.max_age_days = max_age_days
        self.enabled = enabled
        
        if self.enabled:
            # Create cache directory if it doesn't exist
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"OCR cache initialized: {self.cache_dir} (max age: {max_age_days} days)")
        else:
            logger.info("OCR cache disabled")
    
    def _get_content_hash(self, file_content: bytes) -> str:
        """Generate a hash of the file content for cache key."""
        return hashlib.sha256(file_content).hexdigest()[:16]
    
    def _get_cache_path(self, content_hash: str) -> Path:
        """Get the cache file path for a content hash."""
        return self.cache_dir / f"{content_hash}.json"
    
    def _is_cache_valid(self, cache_file: Path) -> bool:
        """Check if a cache file is still valid (not expired)."""
        if not cache_file.exists():
            return False
        
        try:
            # Check file age
            file_age = datetime.now() - datetime.fromtimestamp(cache_file.stat().st_mtime)
            return file_age < timedelta(days=self.max_age_days)
        except Exception as e:
            logger.warning(f"Error checking cache validity: {e}")
            return False
    
    def get(self, file_content: bytes, file_path: Optional[str] = None) -> Optional[str]:
        """
        Get cached OCR result for file content.
        
        Args:
            file_content: Raw file content bytes
            file_path: Optional file path for logging
            
        Returns:
            Cached OCR result or None if not found/expired
        """
        if not self.enabled:
            return None
        
        try:
            content_hash = self._get_content_hash(file_content)
            cache_file = self._get_cache_path(content_hash)
            
            if self._is_cache_valid(cache_file):
                with open(cache_file, 'r', encoding='utf-8') as f:
                    cache_data = json.load(f)
                
                # Verify cache integrity
                if cache_data.get('content_hash') == content_hash:
                    logger.info(f"OCR cache hit for {file_path or content_hash[:8]}...")
                    return cache_data.get('ocr_result', '')
                else:
                    logger.warning(f"OCR cache corrupted for {content_hash}, removing")
                    cache_file.unlink(missing_ok=True)
            
        except Exception as e:
            logger.error(f"Error retrieving from OCR cache: {e}")
        
        return None
    
    def put(self, file_content: bytes, ocr_result: str, file_path: Optional[str] = None,
            metadata: Optional[Dict[str, Any]] = None) -> bool:
        """
        Store OCR result in cache.
        
        Args:
            file_content: Raw file content bytes
            ocr_result: OCR extraction result
            file_path: Optional file path for metadata
            metadata: Optional additional metadata
            
        Returns:
            True if successfully cached, False otherwise
        """
        if not self.enabled:
            return False
        
        try:
            content_hash = self._get_content_hash(file_content)
            cache_file = self._get_cache_path(content_hash)
            
            cache_data = {
                'content_hash': content_hash,
                'ocr_result': ocr_result,
                'file_path': file_path,
                'file_size': len(file_content),
                'cached_at': datetime.now().isoformat(),
                'metadata': metadata or {}
            }
            
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"OCR result cached for {file_path or content_hash[:8]}... ({len(ocr_result)} chars)")
            return True
            
        except Exception as e:
            logger.error(f"Error storing OCR result in cache: {e}")
            return False
    
    def clear_expired(self) -> int:
        """
        Clear expired cache entries.
        
        Returns:
            Number of entries cleared
        """
        if not self.enabled or not self.cache_dir.exists():
            return 0
        
        cleared = 0
        try:
            for cache_file in self.cache_dir.glob("*.json"):
                if not self._is_cache_valid(cache_file):
                    cache_file.unlink()
                    cleared += 1
            
            if cleared > 0:
                logger.info(f"Cleared {cleared} expired OCR cache entries")
                
        except Exception as e:
            logger.error(f"Error clearing expired cache entries: {e}")
        
        return cleared
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        if not self.enabled or not self.cache_dir.exists():
            return {'enabled': False, 'entries': 0}
        
        try:
            cache_files = list(self.cache_dir.glob("*.json"))
            valid_entries = sum(1 for f in cache_files if self._is_cache_valid(f))
            expired_entries = len(cache_files) - valid_entries
            
            total_size = sum(f.stat().st_size for f in cache_files)
            
            return {
                'enabled': True,
                'total_entries': len(cache_files),
                'valid_entries': valid_entries,
                'expired_entries': expired_entries,
                'total_size_bytes': total_size,
                'cache_dir': str(self.cache_dir)
            }
            
        except Exception as e:
            logger.error(f"Error getting cache stats: {e}")
            return {'enabled': True, 'entries': 0, 'error': str(e)}


class CachedOCRWorker:
    """Wrapper that adds caching to any OCR worker."""
    
    def __init__(self, ocr_worker, cache: Optional[OCRCache] = None):
        """
        Initialize cached OCR worker wrapper.
        
        Args:
            ocr_worker: Underlying OCR worker instance
            cache: OCR cache instance (creates default if None)
        """
        self.ocr_worker = ocr_worker
        self.cache = cache or OCRCache()
        
        # Clean up expired cache entries on initialization
        if self.cache.enabled:
            self.cache.clear_expired()
    
    def extract_text(self, file_content: bytes, file_path: Optional[Path] = None) -> str:
        """
        Extract text with caching.
        
        Args:
            file_content: Raw file bytes
            file_path: Optional file path for context
            
        Returns:
            Extracted text content
        """
        file_path_str = str(file_path) if file_path else None
        
        # Try to get from cache first
        cached_result = self.cache.get(file_content, file_path_str)
        if cached_result is not None:
            return cached_result
        
        # Cache miss - call actual OCR
        try:
            logger.info(f"OCR cache miss for {file_path_str or 'unknown'}, calling API...")
            result = self.ocr_worker.extract_text(file_content, file_path)
            
            # Cache the result
            self.cache.put(
                file_content, 
                result, 
                file_path_str,
                metadata={
                    'worker_name': self.ocr_worker.__class__.__name__ if hasattr(self.ocr_worker, '__class__') else 'unknown',
                    'result_length': len(result)
                }
            )
            
            return result
            
        except Exception as e:
            logger.error(f"OCR extraction failed: {e}")
            return ""
    
    def is_available(self) -> bool:
        """Check if the underlying OCR worker is available."""
        return hasattr(self.ocr_worker, 'is_available') and self.ocr_worker.is_available()
    
    def get_name(self) -> str:
        """Get the name of the underlying OCR worker."""
        base_name = getattr(self.ocr_worker, 'get_name', lambda: 'Unknown')()
        return f"Cached{base_name}"
    
    def __getattr__(self, name):
        """Delegate any other method calls to the underlying worker."""
        return getattr(self.ocr_worker, name)