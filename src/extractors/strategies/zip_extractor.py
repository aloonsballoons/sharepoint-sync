"""
ZIP file extractor strategy.

Extracts content from ZIP archives by recursively processing supported file types within them.
"""

import logging
import zipfile
import io
from typing import Optional, List, Dict, Any
from .base_file_extractor import BaseFileExtractor

logger = logging.getLogger(__name__)

class ZipExtractor(BaseFileExtractor):
    """
    ZIP file extractor that recursively processes supported files within ZIP archives.
    
    This extractor:
    1. Opens ZIP files
    2. Iterates through contained files
    3. Recursively extracts content from supported file types
    4. Combines all extracted content into a single result
    """
    
    def __init__(self, content_extractor=None):
        """
        Initialize ZIP extractor.
        
        Args:
            content_extractor: ContentExtractor instance for processing files within ZIP
        """
        self.content_extractor = content_extractor
        self.max_zip_size = 50 * 1024 * 1024  # 50MB limit for ZIP files
        self.max_file_size = 10 * 1024 * 1024  # 10MB limit for individual files within ZIP
        self.max_files_per_zip = 100  # Maximum number of files to process per ZIP
        
    def can_extract(self, file_extension: str, content_type: str) -> bool:
        """
        Check if this is a ZIP file.
        
        Args:
            file_extension: File extension
            content_type: MIME content type
            
        Returns:
            True if this is a ZIP file
        """
        zip_extensions = ['zip']
        zip_content_types = [
            'application/zip',
            'application/x-zip-compressed',
            'application/x-compressed'
        ]
        
        return (
            file_extension.lower() in zip_extensions or
            any(ct in content_type.lower() for ct in zip_content_types)
        )
    
    def extract_content(self, file_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract content from ZIP file by processing all supported files within it.
        
        Args:
            file_content: ZIP file content as bytes
            file_path: Optional file path for logging
            
        Returns:
            Combined content from all supported files within the ZIP
        """
        if len(file_content) > self.max_zip_size:
            logger.warning(f"ZIP file too large ({len(file_content)} bytes), skipping: {file_path}")
            return f"[ZIP file too large - {len(file_content)} bytes - Content extraction skipped]"
        
        logger.info(f"Processing ZIP file: {file_path}")
        extracted_contents = []
        processed_files = 0
        
        try:
            # Create ZIP file object from bytes
            zip_buffer = io.BytesIO(file_content)
            
            with zipfile.ZipFile(zip_buffer, 'r') as zip_file:
                # Get list of files in ZIP
                file_list = zip_file.filelist
                logger.info(f"ZIP contains {len(file_list)} files")
                
                for zip_info in file_list:
                    # Skip directories
                    if zip_info.is_dir():
                        continue
                    
                    # Check limits
                    if processed_files >= self.max_files_per_zip:
                        logger.warning(f"Reached max files per ZIP limit ({self.max_files_per_zip}), stopping")
                        break
                    
                    file_name = zip_info.filename
                    file_size = zip_info.file_size
                    
                    # Skip files that are too large
                    if file_size > self.max_file_size:
                        logger.info(f"Skipping large file in ZIP: {file_name} ({file_size} bytes)")
                        continue
                    
                    # Check if file should be processed based on extension
                    if not self._should_process_file(file_name):
                        logger.debug(f"Skipping unsupported file in ZIP: {file_name}")
                        continue
                    
                    try:
                        # Extract file content
                        with zip_file.open(zip_info) as file_in_zip:
                            nested_file_content = file_in_zip.read()
                        
                        logger.info(f"Processing file from ZIP: {file_name} ({file_size} bytes)")
                        
                        # Process the file using the content extractor
                        file_extension = self._get_file_extension(file_name)
                        nested_content = self._extract_nested_content(
                            nested_file_content, file_name, file_extension
                        )
                        
                        if nested_content and nested_content.strip():
                            # Add section header for organization
                            header = f"\n--- Content from: {file_name} ---\n"
                            extracted_contents.append(header + nested_content)
                            processed_files += 1
                        
                    except Exception as e:
                        logger.error(f"Failed to process file {file_name} from ZIP: {e}")
                        continue
                
        except zipfile.BadZipFile:
            logger.error(f"Invalid ZIP file: {file_path}")
            return "[Invalid ZIP file - Cannot extract contents]"
        except Exception as e:
            logger.error(f"Error processing ZIP file {file_path}: {e}")
            return f"[Error processing ZIP file: {str(e)}]"
        
        if not extracted_contents:
            return f"[ZIP file processed - No supported files found or all files empty]"
        
        # Combine all extracted content
        combined_content = "\n\n".join(extracted_contents)
        
        logger.info(f"ZIP extraction complete: {processed_files} files processed from {file_path}")
        return combined_content
    
    def _should_process_file(self, file_name: str) -> bool:
        """
        Check if a file within the ZIP should be processed.
        
        Args:
            file_name: Name of file within ZIP
            
        Returns:
            True if file should be processed
        """
        # Import here to avoid circular imports
        try:
            from ..sharepoint_extractor import SharePointExtractor
            return not SharePointExtractor.should_skip_file(file_name)
        except ImportError:
            # Fallback - check common supported extensions
            supported_extensions = [
                'txt', 'md', 'rtf', 'csv',
                'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx',
                'pdf', 'msg'
            ]
            file_extension = self._get_file_extension(file_name)
            return file_extension.lower() in supported_extensions
    
    def _get_file_extension(self, file_name: str) -> str:
        """Get file extension from filename."""
        return file_name.split('.')[-1] if '.' in file_name else ''
    
    def _extract_nested_content(self, file_content: bytes, file_name: str, file_extension: str) -> str:
        """
        Extract content from a file within the ZIP.
        
        Args:
            file_content: File content as bytes
            file_name: Name of the file
            file_extension: File extension
            
        Returns:
            Extracted content
        """
        if not self.content_extractor:
            logger.warning("No content extractor available for nested file processing")
            return f"[Content extractor not available for: {file_name}]"
        
        try:
            # Use the content extractor to process the nested file
            content = self.content_extractor.get_content_by_type(
                file_content=file_content,
                content_type='',  # Let the extractor determine from extension
                file_extension=file_extension,
                file_path=file_name,
                site_id=None,  # Not applicable for nested files
                item_id=None   # Not applicable for nested files
            )
            return content
            
        except Exception as e:
            logger.error(f"Failed to extract content from nested file {file_name}: {e}")
            return f"[Error extracting content from: {file_name}]"
    
    def get_supported_extensions(self) -> List[str]:
        """
        Get list of supported file extensions.
        
        Returns:
            List of supported extensions
        """
        return ['zip']
    
    def get_supported_content_types(self) -> List[str]:
        """
        Get list of supported MIME content types.
        
        Returns:
            List of supported content types
        """
        return [
            'application/zip',
            'application/x-zip-compressed',
            'application/x-compressed'
        ]
    
    def requires_graph_api(self) -> bool:
        """
        Check if this extractor requires Graph API conversion.
        
        Returns:
            False - ZIP extraction doesn't require Graph API
        """
        return False
    
    def get_priority(self) -> int:
        """
        Get the priority of this extractor.
        
        Returns:
            Priority value (lower = higher priority)
        """
        return 30  # Higher priority than default to handle ZIP files early