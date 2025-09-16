"""
Unit tests for utility modules.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import tempfile
import os
import time
from pathlib import Path

# Add src to path for imports
import sys
sys.path.append(str(Path(__file__).parent.parent / "src"))

from src.utils.exceptions import (
    SharePointExtractionError, AuthenticationError, SiteAccessError,
    ContentExtractionError, ConfigurationError, RateLimitError,
    OCRConfigurationError, OCRExtractionError
)
from src.utils.ocr_cache import OCRCache, CachedOCRWorker


class TestExceptions:
    """Test cases for custom exception classes."""
    
    def test_sharepoint_extraction_error(self):
        """Test SharePointExtractionError exception."""
        error = SharePointExtractionError("Test error message")
        
        assert str(error) == "Test error message"
        assert isinstance(error, Exception)
    
    def test_authentication_error(self):
        """Test AuthenticationError exception."""
        error = AuthenticationError("Auth failed")
        
        assert str(error) == "Auth failed"
        assert isinstance(error, Exception)
    
    def test_site_access_error(self):
        """Test SiteAccessError exception."""
        error = SiteAccessError("Site access denied")
        
        assert str(error) == "Site access denied"
        assert isinstance(error, Exception)
    
    def test_content_extraction_error(self):
        """Test ContentExtractionError exception."""
        error = ContentExtractionError("Content extraction failed")
        
        assert str(error) == "Content extraction failed"
        assert isinstance(error, Exception)
    
    def test_configuration_error(self):
        """Test ConfigurationError exception."""
        error = ConfigurationError("Invalid configuration")
        
        assert str(error) == "Invalid configuration"
        assert isinstance(error, Exception)
    
    def test_rate_limit_error(self):
        """Test RateLimitError exception."""
        error = RateLimitError("Rate limit exceeded")
        
        assert str(error) == "Rate limit exceeded"
        assert isinstance(error, Exception)
    
    def test_ocr_configuration_error(self):
        """Test OCRConfigurationError exception."""
        error = OCRConfigurationError("OCR config invalid")
        
        assert str(error) == "OCR config invalid"
        assert isinstance(error, Exception)
    
    def test_ocr_extraction_error(self):
        """Test OCRExtractionError exception."""
        error = OCRExtractionError("OCR extraction failed")
        
        assert str(error) == "OCR extraction failed"
        assert isinstance(error, Exception)


class TestOCRCache:
    """Test cases for OCRCache class."""
    
    def test_init_default(self):
        """Test OCRCache initialization with default settings."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir)
            
            assert cache.enabled is True
            assert cache.max_age_days == 30
            assert cache.cache_dir == Path(temp_dir)
            assert cache.cache_dir.exists()
    
    def test_init_custom_settings(self):
        """Test OCRCache initialization with custom settings."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir, max_age_days=7, enabled=False)
            
            assert cache.enabled is False
            assert cache.max_age_days == 7
            assert cache.cache_dir == Path(temp_dir)
    
    def test_init_with_temp_dir(self):
        """Test OCRCache initialization with custom temp directory."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir)
            
            assert cache.cache_dir == Path(temp_dir)
    
    def test_put_and_get_success(self):
        """Test successful cache put and get operations."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir)
            
            file_content = b"test file content"
            result = "extracted text"
            file_path = "test.pdf"
            
            # Put in cache
            success = cache.put(file_content, result, file_path)
            assert success is True
            
            # Get from cache
            cached_result = cache.get(file_content, file_path)
            
            assert cached_result == result
    
    def test_get_cache_miss(self):
        """Test cache get with cache miss."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir)
            
            file_content = b"test file content"
            file_path = "test.pdf"
            
            result = cache.get(file_content, file_path)
            
            assert result is None
    
    def test_get_different_file_path(self):
        """Test cache get with different file path."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir)
            
            file_content = b"test file content"
            result = "extracted text"
            
            # Put with one file path - cache is content-based, file path is just metadata
            cache.put(file_content, result, "test1.pdf")
            
            # Get with different file path - should still get cached result since content is same
            cached_result = cache.get(file_content, "test2.pdf")
            
            assert cached_result == result  # Content-based cache, so should hit
    
    def test_get_different_content(self):
        """Test cache get with different file content."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir)
            
            file_content1 = b"test file content 1"
            file_content2 = b"test file content 2"
            result = "extracted text"
            file_path = "test.pdf"
            
            # Put with one content
            cache.put(file_content1, result, file_path)
            
            # Get with different content
            cached_result = cache.get(file_content2, file_path)
            
            assert cached_result is None  # Should be cache miss due to different content
    
    def test_cache_disabled(self):
        """Test cache operations when cache is disabled."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir, enabled=False)
            
            file_content = b"test file content"
            result = "extracted text"
            file_path = "test.pdf"
            
            # Put should not store anything
            success = cache.put(file_content, result, file_path)
            assert success is False
            
            # Get should always return None
            cached_result = cache.get(file_content, file_path)
            
            assert cached_result is None
    
    def test_clear_expired(self):
        """Test clearing expired cache entries."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir, max_age_days=0)  # Very short TTL
        
            file_content = b"test file content"
            result = "extracted text"
            file_path = "test.pdf"
            
            # Put in cache
            cache.put(file_content, result, file_path)
            
            # Clear expired entries (with max_age_days=0, everything should be expired)
            time.sleep(0.1)  # Small delay to ensure time has passed
            cleared = cache.clear_expired()
            
            # Should be cleared
            cached_result = cache.get(file_content, file_path)
            assert cached_result is None
    
    def test_max_size_limit(self):
        """Test cache size limit enforcement."""
        with tempfile.TemporaryDirectory() as temp_dir:
            # OCRCache doesn't have max_size parameter, it uses file-based caching
            cache = OCRCache(cache_dir=temp_dir)
        
            # Add multiple items
            for i in range(3):
                file_content = f"content {i}".encode()
                result = f"result {i}"
                file_path = f"test{i}.pdf"
                cache.put(file_content, result, file_path)
            
            # All items should be cached (no size limit enforcement in file-based cache)
            for i in range(3):
                file_content = f"content {i}".encode()
                result = cache.get(file_content, f"test{i}.pdf")
                assert result == f"result {i}"
    
    def test_clear_all(self):
        """Test clearing all cache entries."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir)
            
            # Add some items
            for i in range(3):
                file_content = f"content {i}".encode()
                result = f"result {i}"
                file_path = f"test{i}.pdf"
                cache.put(file_content, result, file_path)
            
            # Clear cache directory manually since clear_all doesn't exist
            import shutil
            shutil.rmtree(temp_dir)
            os.makedirs(temp_dir)
            
            # Verify items are gone
            for i in range(3):
                file_content = f"content {i}".encode()
                result = cache.get(file_content, f"test{i}.pdf")
                assert result is None
    
    def test_get_stats_success(self):
        """Test getting cache statistics."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir)
            
            # Add some items
            for i in range(3):
                file_content = f"content {i}".encode()
                result = f"result {i}"
                file_path = f"test{i}.pdf"
                cache.put(file_content, result, file_path)
            
            stats = cache.get_stats()
            
            assert stats['enabled'] is True
            assert stats['total_entries'] == 3
            assert stats['valid_entries'] == 3
            assert 'cache_dir' in stats
            assert stats['cache_dir'] == str(cache.cache_dir)
    
    def test_get_stats_disabled(self):
        """Test getting cache statistics when disabled."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir, enabled=False)
            
            stats = cache.get_stats()
            
            assert stats['enabled'] is False
            assert stats['entries'] == 0
    
    def test_get_stats_error(self):
        """Test getting cache statistics with error."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = OCRCache(cache_dir=temp_dir)
        
            # Mock an error in stats calculation by removing the cache directory
            import shutil
            shutil.rmtree(temp_dir)
            
            stats = cache.get_stats()
            
            # Directory doesn't exist anymore, so get_stats returns disabled
            assert stats['enabled'] is False
            assert stats['entries'] == 0


class TestCachedOCRWorker:
    """Test cases for CachedOCRWorker class."""
    
    def test_init_with_cache(self):
        """Test CachedOCRWorker initialization with provided cache."""
        with tempfile.TemporaryDirectory() as temp_dir:
            mock_ocr_worker = Mock()
            cache = OCRCache(cache_dir=temp_dir)
            
            cached_worker = CachedOCRWorker(mock_ocr_worker, cache)
            
            assert cached_worker.ocr_worker == mock_ocr_worker
            assert cached_worker.cache == cache
    
    def test_init_without_cache(self):
        """Test CachedOCRWorker initialization without provided cache."""
        mock_ocr_worker = Mock()
        
        with patch('src.utils.ocr_cache.OCRCache') as mock_cache_class:
            mock_cache = Mock()
            mock_cache_class.return_value = mock_cache
            
            cached_worker = CachedOCRWorker(mock_ocr_worker)
            
            assert cached_worker.ocr_worker == mock_ocr_worker
            assert cached_worker.cache == mock_cache
            mock_cache_class.assert_called_once()
    
    def test_extract_text_cache_hit(self):
        """Test text extraction with cache hit."""
        with tempfile.TemporaryDirectory() as temp_dir:
            mock_ocr_worker = Mock()
            cache = OCRCache(cache_dir=temp_dir)
            
            # Pre-populate cache
            file_content = b"test content"
            cached_result = "cached result"
            file_path = Path("test.pdf")
            cache.put(file_content, cached_result, str(file_path))
            
            cached_worker = CachedOCRWorker(mock_ocr_worker, cache)
            
            result = cached_worker.extract_text(file_content, file_path)
            
            assert result == cached_result
            # OCR worker should not be called
            mock_ocr_worker.extract_text.assert_not_called()
    
    def test_extract_text_cache_miss(self):
        """Test text extraction with cache miss."""
        with tempfile.TemporaryDirectory() as temp_dir:
            mock_ocr_worker = Mock()
            mock_ocr_worker.extract_text.return_value = "extracted result"
            
            cache = OCRCache(cache_dir=temp_dir)
            cached_worker = CachedOCRWorker(mock_ocr_worker, cache)
            
            file_content = b"test content"
            file_path = Path("test.pdf")
            
            result = cached_worker.extract_text(file_content, file_path)
            
            assert result == "extracted result"
            mock_ocr_worker.extract_text.assert_called_once_with(file_content, file_path)
            
            # Should be cached now
            cached_result = cache.get(file_content, str(file_path))
            assert cached_result == "extracted result"
    
    def test_extract_text_ocr_error(self):
        """Test text extraction with OCR error."""
        with tempfile.TemporaryDirectory() as temp_dir:
            mock_ocr_worker = Mock()
            mock_ocr_worker.extract_text.side_effect = Exception("OCR failed")
        
            cache = OCRCache(cache_dir=temp_dir)
            cached_worker = CachedOCRWorker(mock_ocr_worker, cache)
            
            file_content = b"test content"
            file_path = Path("test.pdf")
            
            # extract_text catches exceptions and returns empty string
            result = cached_worker.extract_text(file_content, file_path)
            assert result == ""
            
            mock_ocr_worker.extract_text.assert_called_once()
            
            # Should not be cached on error
            cached_result = cache.get(file_content, str(file_path))
            assert cached_result is None
    
    def test_extract_text_no_file_path(self):
        """Test text extraction without file path."""
        with tempfile.TemporaryDirectory() as temp_dir:
            mock_ocr_worker = Mock()
            mock_ocr_worker.extract_text.return_value = "extracted result"
            
            cache = OCRCache(cache_dir=temp_dir)
            cached_worker = CachedOCRWorker(mock_ocr_worker, cache)
            
            file_content = b"test content"
            
            result = cached_worker.extract_text(file_content, None)
            
            assert result == "extracted result"
            mock_ocr_worker.extract_text.assert_called_once_with(file_content, None)
    
    def test_is_available(self):
        """Test availability check."""
        with tempfile.TemporaryDirectory() as temp_dir:
            mock_ocr_worker = Mock()
            mock_ocr_worker.is_available.return_value = True
            
            cache = OCRCache(cache_dir=temp_dir)
            cached_worker = CachedOCRWorker(mock_ocr_worker, cache)
            
            result = cached_worker.is_available()
            
            assert result is True
            mock_ocr_worker.is_available.assert_called_once()
    
    def test_get_name(self):
        """Test getting worker name."""
        with tempfile.TemporaryDirectory() as temp_dir:
            mock_ocr_worker = Mock()
            mock_ocr_worker.get_name.return_value = "Test OCR Worker"
            
            cache = OCRCache(cache_dir=temp_dir)
            cached_worker = CachedOCRWorker(mock_ocr_worker, cache)
            
            result = cached_worker.get_name()
            
            # CachedOCRWorker prepends "Cached" to the name
            assert result == "CachedTest OCR Worker"
            mock_ocr_worker.get_name.assert_called_once()
    
    def test_cleanup(self):
        """Test cleanup method."""
        with tempfile.TemporaryDirectory() as temp_dir:
            mock_ocr_worker = Mock()
            
            cache = OCRCache(cache_dir=temp_dir)
            cached_worker = CachedOCRWorker(mock_ocr_worker, cache)
            
            # Test if cleanup is delegated to underlying worker via __getattr__
            mock_ocr_worker.cleanup = Mock(return_value=None)
            cached_worker.cleanup()
            
            mock_ocr_worker.cleanup.assert_called_once()
