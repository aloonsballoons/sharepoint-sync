#!/usr/bin/env python3
"""
Database operations for webhook-triggered document changes.
"""

import logging
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from typing import Dict, Any, Optional
from datetime import datetime
from dotenv import load_dotenv

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class DocumentOperations:
    """Handles database operations for individual document changes via webhooks."""
    
    def __init__(self, db_config: Optional[Dict[str, str]] = None):
        """
        Initialize database operations handler.
        
        Args:
            db_config: Database connection configuration (optional)
        """
        self.db_config = db_config or self._get_db_config_from_env()
        self.db_connection = None
        
        logger.info("Document operations handler initialized")
    
    def _get_db_config_from_env(self) -> Dict[str, str]:
        """Get database configuration from environment variables."""
        load_dotenv()
        
        database_url = os.getenv('DATABASE_URL')
        if database_url:
            return {'dsn': database_url}
        
        # Fallback to individual parameters
        return {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': int(os.getenv('DB_PORT', 5432)),
            'database': os.getenv('DB_NAME'),
            'user': os.getenv('DB_USER'),
            'password': os.getenv('DB_PASSWORD')
        }
    
    def ensure_database_connection(self) -> bool:
        """Ensure database connection is active."""
        try:
            if self.db_connection and not self.db_connection.closed:
                # Test the connection
                with self.db_connection.cursor() as cursor:
                    cursor.execute("SELECT 1")
                return True
        except (psycopg2.Error, AttributeError):
            logger.info("Database connection lost, reconnecting...")
        
        try:
            if 'dsn' in self.db_config:
                self.db_connection = psycopg2.connect(
                    self.db_config['dsn'],
                    cursor_factory=RealDictCursor,
                    keepalives=1,
                    keepalives_idle=30,
                    keepalives_interval=10,
                    keepalives_count=5
                )
            else:
                self.db_connection = psycopg2.connect(
                    cursor_factory=RealDictCursor,
                    keepalives=1,
                    keepalives_idle=30,
                    keepalives_interval=10,
                    keepalives_count=5,
                    **self.db_config
                )
            
            self.db_connection.autocommit = False
            logger.info("Database connection established")
            return True
            
        except psycopg2.Error as e:
            logger.error(f"Failed to connect to database: {e}")
            return False
    
    def insert_single_document(self, table_name: str, document: Dict[str, Any], 
                              site_name: str, site_url: str) -> bool:
        """
        Insert a single document into the database.
        
        Args:
            table_name: Target table name
            document: Document data dictionary
            site_name: Name of the SharePoint site
            site_url: URL of the SharePoint site
            
        Returns:
            True if insertion successful, False otherwise
        """
        logger.info(f"Inserting document '{document.get('title', 'Unknown')}' into table '{table_name}'")
        
        if not self.ensure_database_connection():
            logger.error("Cannot establish database connection for insertion")
            return False
        
        try:
            with self.db_connection.cursor() as cursor:
                # Prepare document data
                doc_data = document.copy()
                # Note: site_name and site_url are passed but not used since the table doesn't have these columns
                # They could be added to the source field if needed
                from src.utils.timezone_utils import ensure_database_format
                
                # Handle created_at: ensure it's in database format
                doc_data['created_at'] = ensure_database_format(doc_data.get('created_at'))
                
                # Handle modified_at: ensure it's in database format
                doc_data['modified_at'] = ensure_database_format(doc_data.get('modified_at'))
                
                # Build INSERT query with UPSERT logic
                columns = list(doc_data.keys())
                placeholders = ', '.join([f'%({col})s' for col in columns])
                update_clause = ', '.join([
                    f'"{col}" = EXCLUDED."{col}"' 
                    for col in columns if col not in ['id', 'document_id', 'created_at']
                ])
                
                query = f'''
                    INSERT INTO "{table_name}" ({', '.join([f'"{col}"' for col in columns])})
                    VALUES ({placeholders})
                    ON CONFLICT (document_id)
                    DO UPDATE SET {update_clause}
                '''
                
                cursor.execute(query, doc_data)
                self.db_connection.commit()
                
                logger.info(f"Successfully inserted/updated document: {doc_data.get('document_id')}")
                return True
                
        except psycopg2.Error as e:
            logger.error(f"Database error inserting document: {e}")
            if self.db_connection:
                self.db_connection.rollback()
            return False
        except Exception as e:
            logger.error(f"Unexpected error inserting document: {e}")
            if self.db_connection:
                self.db_connection.rollback()
            return False
    
    def update_document_by_id(self, table_name: str, document_id: str, 
                             document: Dict[str, Any]) -> bool:
        """
        Update an existing document by document_id.
        
        Args:
            table_name: Target table name
            document_id: SharePoint document ID
            document: Updated document data
            
        Returns:
            True if update successful, False otherwise
        """
        logger.info(f"Updating document {document_id} in table '{table_name}'")
        
        if not self.ensure_database_connection():
            logger.error("Cannot establish database connection for update")
            return False
        
        try:
            with self.db_connection.cursor() as cursor:
                # Check if document exists
                cursor.execute(
                    f'SELECT id FROM "{table_name}" WHERE document_id = %s',
                    (document_id,)
                )
                
                if not cursor.fetchone():
                    logger.warning(f"Document {document_id} not found in table '{table_name}'")
                    return False
                
                # Prepare update data
                update_data = document.copy()
                
                # Log incoming modified_at for debugging
                logger.debug(f"Incoming modified_at: {update_data.get('modified_at')} (type: {type(update_data.get('modified_at'))})")
                
                # Ensure modified_at is in database format
                from src.utils.timezone_utils import ensure_database_format
                update_data['modified_at'] = ensure_database_format(update_data.get('modified_at'))
                
                # Remove fields that shouldn't be updated
                excluded_fields = ['id', 'document_id', 'created_at', 'deleted_at']
                for field in excluded_fields:
                    update_data.pop(field, None)
                
                if not update_data:
                    logger.warning("No fields to update")
                    return False
                
                # Build UPDATE query
                set_clause = ', '.join([f'"{col}" = %({col})s' for col in update_data.keys()])
                update_data['doc_id'] = document_id
                
                query = f'''
                    UPDATE "{table_name}"
                    SET {set_clause}
                    WHERE document_id = %(doc_id)s
                '''
                
                # Debug: Log the actual timestamp being sent
                logger.debug(f"UPDATE query parameters - modified_at: {update_data.get('modified_at')} (type: {type(update_data.get('modified_at'))})")
                
                cursor.execute(query, update_data)
                rows_affected = cursor.rowcount
                self.db_connection.commit()
                
                if rows_affected > 0:
                    logger.info(f"Successfully updated document: {document_id}")
                    return True
                else:
                    logger.warning(f"No rows updated for document: {document_id}")
                    return False
                
        except psycopg2.Error as e:
            logger.error(f"Database error updating document: {e}")
            if self.db_connection:
                self.db_connection.rollback()
            return False
        except Exception as e:
            logger.error(f"Unexpected error updating document: {e}")
            if self.db_connection:
                self.db_connection.rollback()
            return False
    
    def soft_delete_document(self, table_name: str, document_id: str, 
                           deleted_at: Optional[datetime] = None) -> bool:
        """
        Soft delete a document by setting deleted_at timestamp.
        
        Args:
            table_name: Target table name
            document_id: SharePoint document ID
            deleted_at: Optional deletion timestamp (defaults to current time)
            
        Returns:
            True if deletion successful, False otherwise
        """
        logger.info(f"Soft deleting document {document_id} in table '{table_name}'")
        
        if not self.ensure_database_connection():
            logger.error("Cannot establish database connection for deletion")
            return False
        
        try:
            with self.db_connection.cursor() as cursor:
                # Check if document exists and is not already deleted
                cursor.execute(
                    f'SELECT id, deleted_at FROM "{table_name}" WHERE document_id = %s',
                    (document_id,)
                )
                
                result = cursor.fetchone()
                if not result:
                    logger.warning(f"Document {document_id} not found in table '{table_name}'")
                    return False
                
                if result['deleted_at'] is not None:
                    logger.info(f"Document {document_id} is already deleted")
                    return True
                
                # Ensure deleted_at is in database format
                from src.utils.timezone_utils import ensure_database_format
                delete_timestamp = ensure_database_format(deleted_at)
                
                query = f'''
                    UPDATE "{table_name}"
                    SET deleted_at = %s, modified_at = %s
                    WHERE document_id = %s
                '''
                
                cursor.execute(query, (delete_timestamp, delete_timestamp, document_id))
                rows_affected = cursor.rowcount
                self.db_connection.commit()
                
                if rows_affected > 0:
                    logger.info(f"Successfully soft deleted document: {document_id}")
                    return True
                else:
                    logger.warning(f"No rows updated for document deletion: {document_id}")
                    return False
                
        except psycopg2.Error as e:
            logger.error(f"Database error deleting document: {e}")
            if self.db_connection:
                self.db_connection.rollback()
            return False
        except Exception as e:
            logger.error(f"Unexpected error deleting document: {e}")
            if self.db_connection:
                self.db_connection.rollback()
            return False
    
    def get_document_by_id(self, table_name: str, document_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve a document by document_id.
        
        Args:
            table_name: Target table name
            document_id: SharePoint document ID
            
        Returns:
            Document data dictionary or None if not found
        """
        logger.debug(f"Retrieving document {document_id} from table '{table_name}'")
        
        if not self.ensure_database_connection():
            logger.error("Cannot establish database connection for retrieval")
            return None
        
        try:
            with self.db_connection.cursor() as cursor:
                cursor.execute(
                    f'SELECT * FROM "{table_name}" WHERE document_id = %s',
                    (document_id,)
                )
                
                result = cursor.fetchone()
                if result:
                    return dict(result)
                else:
                    logger.debug(f"Document {document_id} not found in table '{table_name}'")
                    return None
                
        except psycopg2.Error as e:
            logger.error(f"Database error retrieving document: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error retrieving document: {e}")
            return None
    
    def close_connection(self):
        """Close database connection."""
        if self.db_connection:
            try:
                self.db_connection.close()
                logger.info("Database connection closed")
            except Exception as e:
                logger.error(f"Error closing database connection: {e}")


def main():
    """Test the document operations."""
    ops = DocumentOperations()
    
    # Test document data
    test_doc = {
        'document_id': 'test-doc-123',
        'title': 'Test Document',
        'file_type': 'docx',
        'file_size': 1024,
        'file_path': '/test/document.docx'
    }
    
    # Test operations
    table_name = 'test_table'
    
    print("Testing document operations...")
    print(f"Insert: {ops.insert_single_document(table_name, test_doc, 'Test Site', 'https://test.sharepoint.com')}")
    print(f"Update: {ops.update_document_by_id(table_name, 'test-doc-123', {'title': 'Updated Document'})}")
    print(f"Soft delete: {ops.soft_delete_document(table_name, 'test-doc-123')}")
    
    ops.close_connection()


if __name__ == '__main__':
    main()