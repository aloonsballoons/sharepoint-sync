"""
MSG file extractor strategy (Outlook email messages).
"""

import logging
import tempfile
from pathlib import Path
from typing import Optional, List

from .base_file_extractor import BaseFileExtractor

logger = logging.getLogger(__name__)

class MsgExtractor(BaseFileExtractor):
    """Extractor for MSG files (Outlook email messages)."""
    
    def can_extract(self, file_extension: str, content_type: str) -> bool:
        """Check if this is an MSG file."""
        return (file_extension.lower() == 'msg' or 
                'application/vnd.ms-outlook' in content_type.lower())
    
    def extract_content(self, file_content: bytes, file_path: Optional[str] = None) -> str:
        """
        Extract content from MSG files (Outlook email messages).
        
        Args:
            file_content: Raw file content as bytes
            file_path: Optional file path for logging
            
        Returns:
            Extracted email content including subject, sender, recipients, and body
        """
        try:
            import extract_msg
            
            # Create a temporary file since extract_msg works with file paths
            with tempfile.NamedTemporaryFile(suffix='.msg', delete=False) as temp_file:
                temp_file.write(file_content)
                temp_file_path = temp_file.name
            
            try:
                # Extract the MSG file
                msg = extract_msg.Message(temp_file_path)
                
                # Extract metadata and content
                content_parts = []
                
                # Add subject
                if msg.subject:
                    content_parts.append(f"Subject: {msg.subject}")
                
                # Add sender information
                if msg.sender:
                    content_parts.append(f"From: {msg.sender}")
                
                # Add recipients
                if msg.to:
                    content_parts.append(f"To: {msg.to}")
                if msg.cc:
                    content_parts.append(f"CC: {msg.cc}")
                if msg.bcc:
                    content_parts.append(f"BCC: {msg.bcc}")
                
                # Add date
                if msg.date:
                    content_parts.append(f"Date: {msg.date}")
                
                # Add body content
                if msg.body:
                    content_parts.append(f"Body:\n{msg.body}")
                
                # Add attachments info (without extracting them)
                if hasattr(msg, 'attachments') and msg.attachments:
                    attachment_names = []
                    for attachment in msg.attachments:
                        if hasattr(attachment, 'longFilename') and attachment.longFilename:
                            attachment_names.append(attachment.longFilename)
                        elif hasattr(attachment, 'shortFilename') and attachment.shortFilename:
                            attachment_names.append(attachment.shortFilename)
                    
                    if attachment_names:
                        content_parts.append(f"Attachments: {', '.join(attachment_names)}")
                
                result = '\n\n'.join(content_parts)
                logger.info(f"Extracted {len(result)} characters from MSG: {file_path}")
                return result
                
            finally:
                # Clean up temporary file
                try:
                    Path(temp_file_path).unlink()
                except Exception:
                    pass
                    
        except ImportError:
            logger.warning(f"extract-msg not installed - cannot extract MSG content: {file_path}")
            return "[MSG extraction requires extract-msg - install with: pip install extract-msg]"
        except Exception as e:
            logger.error(f"Error extracting MSG content from {file_path}: {e}")
            return f"[Error extracting MSG content: {str(e)}]"
    
    def get_supported_extensions(self) -> List[str]:
        """Get supported file extensions."""
        return ['msg']
    
    def get_supported_content_types(self) -> List[str]:
        """Get supported MIME content types."""
        return ['application/vnd.ms-outlook']
    
    def requires_graph_api(self) -> bool:
        """MSG has native extraction, doesn't require Graph API."""
        return False
    
    def get_priority(self) -> int:
        """Medium priority since it requires external library."""
        return 20