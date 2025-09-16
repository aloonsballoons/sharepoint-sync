"""
File utility functions for the SharePoint extraction pipeline.
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

class FileUtils:
    """Utility class for file operations."""
    
    @staticmethod
    def ensure_directory(path: Path) -> Path:
        """
        Ensure a directory exists, creating it if necessary.
        
        Args:
            path: Path to the directory
            
        Returns:
            Path object for the directory
        """
        path.mkdir(parents=True, exist_ok=True)
        return path
    
    @staticmethod
    def generate_filename(base_name: str, extension: str, 
                         include_timestamp: bool = True) -> str:
        """
        Generate a filename with optional timestamp.
        
        Args:
            base_name: Base name for the file
            extension: File extension (without dot)
            include_timestamp: Whether to include timestamp
            
        Returns:
            Generated filename
        """
        if include_timestamp:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            return f"{base_name}_{timestamp}.{extension}"
        else:
            return f"{base_name}.{extension}"
    
    @staticmethod
    def save_json(data: Any, file_path: Path, indent: int = 2) -> bool:
        """
        Save data to JSON file.
        
        Args:
            data: Data to save
            file_path: Path to save the file
            indent: JSON indentation
            
        Returns:
            True if successful, False otherwise
        """
        try:
            FileUtils.ensure_directory(file_path.parent)
            
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=indent, ensure_ascii=False, default=str)
            
            logger.info(f"Saved JSON file: {file_path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to save JSON file {file_path}: {e}")
            return False
    
    @staticmethod
    def load_json(file_path: Path) -> Optional[Any]:
        """
        Load data from JSON file.
        
        Args:
            file_path: Path to the JSON file
            
        Returns:
            Loaded data or None if failed
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
                
        except FileNotFoundError:
            logger.error(f"JSON file not found: {file_path}")
            return None
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in file {file_path}: {e}")
            return None
        except Exception as e:
            logger.error(f"Failed to load JSON file {file_path}: {e}")
            return None
    
    @staticmethod
    def clean_filename(filename: str, replacement: str = "_") -> str:
        """
        Clean a filename by removing or replacing invalid characters.
        
        Args:
            filename: Original filename
            replacement: Character to replace invalid characters with
            
        Returns:
            Cleaned filename
        """
        # Characters that are invalid in filenames
        invalid_chars = '<>:"/\\|?*'
        
        cleaned = filename
        for char in invalid_chars:
            cleaned = cleaned.replace(char, replacement)
        
        # Remove leading/trailing periods and spaces
        cleaned = cleaned.strip('. ')
        
        # Ensure filename is not empty
        if not cleaned:
            cleaned = "unnamed_file"
        
        return cleaned
    
    @staticmethod
    def get_file_stats(files_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Generate statistics about extracted files.
        
        Args:
            files_data: List of file data dictionaries
            
        Returns:
            Statistics dictionary
        """
        if not files_data:
            return {
                'total_files': 0,
                'file_types': {},
                'total_size_bytes': 0,
                'files_with_content': 0
            }
        
        # Count by file type
        file_types = {}
        total_size = 0
        files_with_content = 0
        
        for file_data in files_data:
            title = file_data.get('title', '')
            size_bytes = file_data.get('size_bytes', 0)  # Will be 0 if not present
            content = file_data.get('content', '')
            
            # Extract file extension
            if '.' in title:
                ext = title.split('.')[-1].lower()
                file_types[ext] = file_types.get(ext, 0) + 1
            else:
                file_types['no_extension'] = file_types.get('no_extension', 0) + 1
            
            # Add to total size (will be 0 if size_bytes not present)
            total_size += size_bytes
            
            # Check if file has extracted content
            if content and not content.startswith('[') and not content.startswith('Error'):
                files_with_content += 1
        
        return {
            'total_files': len(files_data),
            'file_types': dict(sorted(file_types.items())),
            'total_size_bytes': total_size,
            'total_size_mb': round(total_size / (1024 * 1024), 2),
            'files_with_content': files_with_content,
            'extraction_rate': round(files_with_content / len(files_data) * 100, 1) if files_data else 0
        }
    
    @staticmethod
    def format_file_size(size_bytes: int) -> str:
        """
        Format file size in human-readable format.
        
        Args:
            size_bytes: Size in bytes
            
        Returns:
            Formatted size string
        """
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB" 