#!/usr/bin/env python3
"""
Data Ingestion Pipeline for SharePoint Content Extraction and Database Population

This script:
1. Extracts content from SharePoint URLs using sharepoint_extractor
2. Creates database tables based on table_config if auto_create is true
3. Populates tables with extracted data
"""

import json
import logging
import sys
import os
import time
import psycopg2
from psycopg2.extras import RealDictCursor
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
import argparse
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from src.auth.graph_auth import GraphAuthenticator
from src.extractors.sharepoint_extractor import SharePointExtractor
from src.database.generate_table_ddl import generate_table_ddl
from src.utils.exceptions import (
    SharePointExtractionError,
    AuthenticationError,
    ConfigurationError
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('data_ingestion.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class DataIngestionPipeline:
    """Manages the complete data ingestion pipeline from SharePoint to database."""
    
    def __init__(self, config_path: str, db_config: Optional[Dict[str, str]] = None, output_file: Optional[str] = None):
        """
        Initialize the data ingestion pipeline.
        
        Args:
            config_path: Path to sites configuration JSON file
            db_config: Database connection configuration (optional)
            output_file: Custom output file path for JSON results (optional)
        """
        self.config_path = Path(config_path)
        self.db_config = db_config or self._get_db_config_from_env()
        self.config = None
        self.extractor = None
        self.db_connection = None
        self.output_file = output_file
        
        logger.info(f"Initializing Data Ingestion Pipeline with config: {self.config_path}")
        
    def _get_db_config_from_env(self) -> Dict[str, str]:
        """Get database configuration from environment variables."""
        database_url = os.getenv('DATABASE_URL')
        if database_url:
            return {'dsn': database_url}
        
        # No DATABASE_URL found - raise configuration error
        error_msg = "DATABASE_URL environment variable is required but not set"
        logger.error(error_msg)
        raise ConfigurationError(error_msg)
    
    def load_config(self) -> Dict[str, Any]:
        """Load and validate the sites configuration."""
        logger.info(f"Loading configuration from: {self.config_path}")
        
        if not self.config_path.exists():
            raise ConfigurationError(f"Configuration file not found: {self.config_path}")
        
        try:
            with open(self.config_path, 'r') as f:
                self.config = json.load(f)
            
            # Validate required fields
            if 'sites' not in self.config:
                raise ConfigurationError("Configuration must contain 'sites' field")
            
            # Validate table configuration
            sites = self.config['sites']
            global_table_config = self.config.get('table_config')
            
            # Check if any sites have table_config or if there's a global one
            sites_with_table_config = [site for site in sites if site.get('table_config')]
            
            if not sites_with_table_config and not global_table_config:
                logger.warning("No table_config found in individual sites or globally - sites will be skipped")
            elif global_table_config:
                logger.info(f"Global table_config found: target_table='{global_table_config.get('target_table')}', auto_create={global_table_config.get('auto_create', False)}")
                sites_without_table_config = [site for site in sites if not site.get('table_config')]
                if sites_without_table_config:
                    logger.info(f"{len(sites_without_table_config)} site(s) will use global table_config")
            
            logger.info(f"Successfully loaded configuration with {len(sites)} sites")
            return self.config
            
        except json.JSONDecodeError as e:
            raise ConfigurationError(f"Invalid JSON in configuration file: {e}")
        except Exception as e:
            raise ConfigurationError(f"Failed to load configuration: {e}")
    
    def initialize_extractor(self) -> SharePointExtractor:
        """Initialize the SharePoint extractor with authentication."""
        logger.info("Initializing SharePoint extractor")
        
        try:
            # Initialize authenticator
            auth = GraphAuthenticator(
                tenant_id=os.getenv('AZURE_TENANT_ID'),
                client_id=os.getenv('AZURE_CLIENT_ID'),
                client_secret=os.getenv('AZURE_CLIENT_SECRET')
            )
            
            # Get access token
            access_token = auth.get_access_token()
            if not access_token:
                raise AuthenticationError("Failed to obtain access token")
            
            # Initialize extractor with authenticator for automatic token refresh
            self.extractor = SharePointExtractor(
                authenticator=auth,
                enable_content_extraction=True,
                config=self.config
            )
            
            logger.info("SharePoint extractor initialized successfully")
            return self.extractor
            
        except Exception as e:
            logger.error(f"Failed to initialize extractor: {e}")
            raise
    
    def connect_to_database(self) -> psycopg2.extensions.connection:
        """Establish connection to the database with keepalive settings."""
        logger.info("Connecting to database")
        
        try:
            # Add connection parameters for keepalive and timeouts
            connection_params = {
                **self.db_config,
                'cursor_factory': RealDictCursor,
                'keepalives': 1,  # Enable TCP keepalive
                'keepalives_idle': 30,  # Seconds before sending keepalive
                'keepalives_interval': 10,  # Interval between keepalive probes
                'keepalives_count': 5,  # Number of keepalive probes before timeout
                'connect_timeout': 30,  # Connection timeout in seconds
            }
            
            self.db_connection = psycopg2.connect(**connection_params)
            self.db_connection.autocommit = False
            logger.info("Successfully connected to database with keepalive settings")
            return self.db_connection
            
        except psycopg2.Error as e:
            logger.error(f"Database connection failed: {e}")
            raise
    
    def ensure_database_connection(self) -> bool:
        """Ensure database connection is active, reconnect if necessary."""
        try:
            if self.db_connection and not self.db_connection.closed:
                # Test the connection
                with self.db_connection.cursor() as cursor:
                    cursor.execute("SELECT 1")
                return True
        except (psycopg2.Error, AttributeError):
            logger.info("Database connection lost, attempting to reconnect...")
        
        try:
            # Close the old connection if it exists
            if self.db_connection:
                try:
                    self.db_connection.close()
                except:
                    pass
            
            # Reconnect
            self.connect_to_database()
            return True
        except Exception as e:
            logger.error(f"Failed to reconnect to database: {e}")
            return False
    
    def create_table_if_needed(self, table_name: str, description: Optional[str] = None) -> bool:
        """
        Create a table if it doesn't exist and auto_create is enabled.
        
        Args:
            table_name: Name of the table to create
            description: Optional table description
            
        Returns:
            True if table was created or already exists, False otherwise
        """
        logger.info(f"Checking/creating table: {table_name}")
        
        try:
            with self.db_connection.cursor() as cursor:
                # Check if table exists by trying to query it
                try:
                    cursor.execute(f'SELECT 1 FROM "{table_name}" LIMIT 0;')
                    exists = True
                    logger.info(f"Table '{table_name}' already exists")
                    return True
                except psycopg2.ProgrammingError:
                    # Table doesn't exist, rollback and continue to create it
                    self.db_connection.rollback()
                    exists = False
                
                # Generate DDL using the generate_table_ddl function
                logger.info(f"Creating table '{table_name}'")
                ddl = generate_table_ddl(table_name, description)
                
                # Execute the DDL
                cursor.execute(ddl)
                
                self.db_connection.commit()
                logger.info(f"Successfully created table '{table_name}'")
                
                # Verify RLS is enabled (non-blocking)
                rls_enabled = self._verify_rls_enabled(table_name)
                if not rls_enabled:
                    logger.warning(f"RLS verification failed for table '{table_name}', but continuing...")
                
                return True
                
        except psycopg2.Error as e:
            self.db_connection.rollback()
            logger.error(f"Failed to create table '{table_name}': {e}")
            return False
    
    def _verify_rls_enabled(self, table_name: str) -> bool:
        """
        Verify that Row Level Security is enabled on the table.
        
        Args:
            table_name: Name of the table to check
            
        Returns:
            True if RLS is enabled, False otherwise
        """
        try:
            with self.db_connection.cursor() as cursor:
                cursor.execute("""
                    SELECT relrowsecurity 
                    FROM pg_class 
                    WHERE relname = %s AND relkind = 'r'
                """, (table_name.lower(),))
                
                result = cursor.fetchone()
                if result and result[0]:
                    logger.info(f"Row Level Security is enabled on table '{table_name}'")
                    return True
                else:
                    logger.warning(f"Row Level Security is NOT enabled on table '{table_name}'")
                    return False
                    
        except psycopg2.Error as e:
            logger.error(f"Failed to verify RLS status for table '{table_name}': {e}")
            return False
    
    def insert_documents(self, table_name: str, documents: List[Dict[str, Any]], 
                        site_name: str, site_url: str) -> int:
        """
        Insert extracted documents into the database table.
        
        Args:
            table_name: Target table name
            documents: List of extracted documents
            site_name: Name of the SharePoint site
            site_url: URL of the SharePoint site
            
        Returns:
            Number of documents inserted/updated
        """
        logger.info(f"Inserting {len(documents)} documents into table '{table_name}'")
        
        if not documents:
            logger.warning("No documents to insert")
            return 0
        
        # Ensure database connection is active before inserting
        if not self.ensure_database_connection():
            logger.error("Cannot establish database connection for insertion")
            raise ConnectionError("Database connection failed")
        
        # Log first document for debugging
        if documents:
            first_doc = documents[0]
            logger.debug(f"First document to insert: ID={first_doc.get('document_id')}, Title={first_doc.get('title')}")
        
        inserted_count = 0
        updated_count = 0
        
        try:
            with self.db_connection.cursor() as cursor:
                for idx, doc in enumerate(documents):
                    # Create a savepoint for each document
                    savepoint_name = f"doc_insert_{idx}"
                    cursor.execute(f"SAVEPOINT {savepoint_name}")
                    
                    try:
                        # Use the SharePoint item ID directly as document_id
                        document_id = doc.get('document_id', '')
                        
                        if not document_id:
                            logger.warning(f"Skipping document without ID: {doc.get('title', 'Unknown')}")
                            cursor.execute(f"RELEASE SAVEPOINT {savepoint_name}")
                            continue
                        
                        # Prepare document data
                        title = doc.get('title', 'Untitled')
                        source = doc.get('source', '')  # Use the actual source path from extractor
                        url = doc.get('url', '')
                        content = doc.get('content', '')
                        created_at = doc.get('created_at')
                        modified_at = doc.get('modified_at')
                        created_by = doc.get('created_by', '')
                        
                        # Sanitize text fields to remove NUL characters and other problematic bytes
                        def sanitize_text(text):
                            """Remove NUL characters and other problematic bytes from text."""
                            if not text:
                                return text
                            # Remove NUL characters (0x00) that cause PostgreSQL errors
                            text = text.replace('\x00', '')
                            # Clean any other problematic control characters
                            text = text.encode('utf-8', errors='ignore').decode('utf-8')
                            # Remove any remaining non-printable characters except common whitespace
                            import string
                            printable_chars = set(string.printable)
                            return ''.join(c for c in text if c in printable_chars or c in '\n\r\t')
                        
                        # Apply sanitization to all text fields
                        title = sanitize_text(title)
                        source = sanitize_text(source)
                        url = sanitize_text(url)
                        content = sanitize_text(content)
                        created_by = sanitize_text(created_by)
                        
                        # Convert timestamps to proper format if they're strings
                        if created_at:
                            if isinstance(created_at, str):
                                try:
                                    # Parse ISO format timestamp and ensure AEST timezone
                                    from src.utils.timezone_utils import AEST
                                    parsed_dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                                    # Convert to AEST and make timezone-naive for database storage
                                    created_at = parsed_dt.astimezone(AEST).replace(tzinfo=None)
                                except Exception as e:
                                    logger.debug(f"Failed to parse created_at timestamp '{created_at}': {e}")
                                    created_at = None
                        else:
                            created_at = None
                        
                        if modified_at:
                            if isinstance(modified_at, str):
                                try:
                                    # Parse ISO format timestamp and ensure AEST timezone
                                    from src.utils.timezone_utils import AEST
                                    parsed_dt = datetime.fromisoformat(modified_at.replace('Z', '+00:00'))
                                    # Convert to AEST and make timezone-naive for database storage
                                    modified_at = parsed_dt.astimezone(AEST).replace(tzinfo=None)
                                except Exception as e:
                                    logger.debug(f"Failed to parse modified_at timestamp '{modified_at}': {e}")
                                    modified_at = None
                        else:
                            modified_at = None
                        
                        # Insert or update document
                        cursor.execute(f"""
                            INSERT INTO "{table_name}" 
                            (document_id, title, source, url, content, created_at, modified_at, created_by)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (document_id) 
                            DO UPDATE SET 
                                title = EXCLUDED.title,
                                source = EXCLUDED.source,
                                url = EXCLUDED.url,
                                content = EXCLUDED.content,
                                modified_at = EXCLUDED.modified_at,
                                created_by = EXCLUDED.created_by
                            RETURNING (xmax = 0) AS inserted;
                        """, (document_id, title, source, url, content, created_at, modified_at, created_by))
                        
                        result = cursor.fetchone()
                        if result['inserted']:
                            inserted_count += 1
                        else:
                            updated_count += 1
                        
                        # Release the savepoint on success
                        cursor.execute(f"RELEASE SAVEPOINT {savepoint_name}")
                            
                    except Exception as e:
                        # Log detailed error information
                        logger.error(f"Failed to insert document '{doc.get('title', 'Unknown')}': {e}")
                        logger.debug(f"Document ID: {document_id}")
                        logger.debug(f"Title: {title[:100] if title else 'None'}")
                        logger.debug(f"Source: {source[:100] if source else 'None'}")
                        logger.debug(f"URL: {url[:200] if url else 'None'}")
                        logger.debug(f"Content length: {len(content) if content else 0}")
                        logger.debug(f"Created at: {created_at}")
                        logger.debug(f"Modified at: {modified_at}")
                        logger.debug(f"Created by: {created_by}")
                        
                        # Rollback to the savepoint to recover the transaction
                        try:
                            cursor.execute(f"ROLLBACK TO SAVEPOINT {savepoint_name}")
                            cursor.execute(f"RELEASE SAVEPOINT {savepoint_name}")
                        except Exception as rollback_error:
                            logger.error(f"Failed to rollback savepoint: {rollback_error}")
                            # If savepoint rollback fails, we need to rollback the entire transaction
                            self.db_connection.rollback()
                            # Re-raise to exit the loop since transaction is now invalid
                            raise
                        
                        continue
                
                self.db_connection.commit()
                logger.info(f"Successfully inserted {inserted_count} new documents, updated {updated_count} existing documents")
                return inserted_count + updated_count
                
        except Exception as e:
            self.db_connection.rollback()
            logger.error(f"Failed to insert documents: {e}")
            raise
    
    def extract_site_content(self, site_config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract content from a SharePoint site.
        
        Args:
            site_config: Site configuration dictionary
            
        Returns:
            Extraction results
        """
        site_name = site_config.get('name', 'Unknown Site')
        site_url = site_config.get('url')
        paths = site_config.get('paths', ['/'])
        
        logger.info(f"Extracting content from site: {site_name} ({site_url})")
        logger.info(f"Paths to extract: {paths}")
        
        try:
            # Extract content from SharePoint
            results = self.extractor.extract(
                site_url=site_url,
                folder_paths=paths,
                recursive=True
            )
            
            # Log extraction summary
            total_files = len(results.get('all_files', []))
            extracted_files = len(results.get('extracted_files', []))
            logger.info(f"Extraction complete for {site_name}: {extracted_files}/{total_files} files extracted")
            
            return results
            
        except SharePointExtractionError as e:
            logger.error(f"SharePoint extraction failed for {site_name}: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error during extraction for {site_name}: {e}")
            raise
    
    def process_site(self, site_config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a single site: extract content and populate database.
        
        Args:
            site_config: Site configuration dictionary
            
        Returns:
            Processing results
        """
        site_name = site_config.get('name', 'Unknown Site')
        logger.info(f"Processing site: {site_name}")
        
        results = {
            'site_name': site_name,
            'status': 'pending',
            'extracted_count': 0,
            'inserted_count': 0,
            'errors': []
        }
        
        try:
            # Check table configuration (site-specific first, then global fallback)
            table_config = site_config.get('table_config', {})
            
            # If no site-specific table_config, try global table_config
            if not table_config and 'table_config' in self.config:
                table_config = self.config['table_config']
                logger.info(f"Using global table_config for site {site_name}")
            
            table_name = table_config.get('target_table')
            
            if not table_name:
                error_msg = f"No target table specified for site {site_name} (checked both site-specific and global table_config)"
                logger.warning(error_msg)
                results['status'] = 'skipped'
                results['errors'].append(error_msg)
                return results
            
            # Create table if needed
            if table_config.get('auto_create', False):
                table_created = self.create_table_if_needed(
                    table_name,
                    table_config.get('description')
                )
                if not table_created:
                    error_msg = f"Failed to create table {table_name}"
                    results['status'] = 'failed'
                    results['errors'].append(error_msg)
                    return results
            
            # Extract content from SharePoint
            extraction_results = self.extract_site_content(site_config)
            extracted_files = extraction_results.get('extracted_files', [])
            results['extracted_count'] = len(extracted_files)
            
            # Insert documents into database
            if extracted_files:
                # Ensure database connection is fresh before insertion
                # This is important after long extraction processes
                logger.info("Refreshing database connection before insertion")
                if not self.ensure_database_connection():
                    error_msg = "Failed to establish database connection for insertion"
                    results['status'] = 'failed'
                    results['errors'].append(error_msg)
                    return results
                
                # Process documents in batches to avoid timeouts and memory issues
                batch_size = 100  # Process 100 documents at a time
                total_inserted = 0
                total_files = len(extracted_files)
                
                for i in range(0, total_files, batch_size):
                    batch = extracted_files[i:i + batch_size]
                    batch_end = min(i + batch_size, total_files)
                    logger.info(f"Processing batch {i//batch_size + 1}/{(total_files + batch_size - 1)//batch_size} (documents {i+1}-{batch_end} of {total_files})")
                    
                    # Check connection before each batch
                    if not self.ensure_database_connection():
                        logger.error(f"Lost database connection at batch {i//batch_size + 1}")
                        break
                    
                    batch_inserted = self.insert_documents(
                        table_name,
                        batch,
                        site_name,
                        site_config.get('url')
                    )
                    total_inserted += batch_inserted
                    
                    # Small delay between batches to avoid overwhelming the database
                    if i + batch_size < total_files:
                        time.sleep(0.5)
                
                results['inserted_count'] = total_inserted
                logger.info(f"Total documents inserted: {total_inserted} of {total_files}")
            
            results['status'] = 'completed'
            logger.info(f"Successfully processed site {site_name}: {results['inserted_count']} documents in table {table_name}")
            
        except Exception as e:
            results['status'] = 'failed'
            results['errors'].append(str(e))
            logger.error(f"Failed to process site {site_name}: {e}")
        
        return results
    
    def process_site_dry_run(self, site_config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a single site in dry run mode: extract content only, no database operations.
        
        Args:
            site_config: Site configuration dictionary
            
        Returns:
            Processing results with extracted content
        """
        site_name = site_config.get('name', 'Unknown Site')
        logger.info(f"Processing site (DRY RUN): {site_name}")
        
        results = {
            'site_name': site_name,
            'status': 'pending',
            'extracted_count': 0,
            'inserted_count': 0,  # Always 0 in dry run
            'extracted_documents': [],  # Include actual extracted documents
            'errors': []
        }
        
        try:
            # Extract content from SharePoint
            extraction_results = self.extract_site_content(site_config)
            extracted_files = extraction_results.get('extracted_files', [])
            results['extracted_count'] = len(extracted_files)
            results['extracted_documents'] = extracted_files
            
            results['status'] = 'completed'
            logger.info(f"Successfully processed site {site_name} (DRY RUN): {results['extracted_count']} documents extracted")
            
        except Exception as e:
            results['status'] = 'failed'
            results['errors'].append(str(e))
            logger.error(f"Failed to process site {site_name} (DRY RUN): {e}")
        
        return results
    
    def run(self, dry_run: bool = False) -> Dict[str, Any]:
        """
        Run the complete data ingestion pipeline.
        
        Args:
            dry_run: If True, only extract content without database operations
            
        Returns:
            Summary of ingestion results
        """
        logger.info("Starting data ingestion pipeline")
        if dry_run:
            logger.info("DRY RUN MODE - No database operations will be performed")
        
        start_time = datetime.now()
        
        summary = {
            'start_time': start_time.isoformat(),
            'dry_run': dry_run,
            'sites_processed': 0,
            'total_extracted': 0,
            'total_inserted': 0,
            'sites': [],
            'errors': []
        }
        
        try:
            # Load configuration
            self.load_config()
            
            # Initialize extractor
            self.initialize_extractor()
            
            # Connect to database only if not in dry run mode
            if not dry_run:
                self.connect_to_database()
            
            # Process each site
            sites = self.config.get('sites', [])
            logger.info(f"Processing {len(sites)} sites")
            
            for site_config in sites:
                try:
                    if dry_run:
                        site_results = self.process_site_dry_run(site_config)
                    else:
                        site_results = self.process_site(site_config)
                    summary['sites'].append(site_results)
                    
                    if site_results['status'] == 'completed':
                        summary['sites_processed'] += 1
                        summary['total_extracted'] += site_results['extracted_count']
                        summary['total_inserted'] += site_results['inserted_count']
                        
                except Exception as e:
                    error_msg = f"Failed to process site: {e}"
                    logger.error(error_msg)
                    summary['errors'].append(error_msg)
            
            # Calculate duration
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            summary['end_time'] = end_time.isoformat()
            summary['duration_seconds'] = duration
            
            # Log summary
            logger.info("=" * 60)
            logger.info("Data Ingestion Pipeline Complete")
            if dry_run:
                logger.info("DRY RUN MODE - No database operations performed")
            logger.info(f"Sites Processed: {summary['sites_processed']}/{len(sites)}")
            logger.info(f"Total Documents Extracted: {summary['total_extracted']}")
            if not dry_run:
                logger.info(f"Total Documents Inserted: {summary['total_inserted']}")
            logger.info(f"Duration: {duration:.2f} seconds")
            logger.info("=" * 60)
            
            # Export results if configured or in dry run mode
            if self.config.get('output_settings', {}).get('export_json') or dry_run:
                self._export_summary(summary)
            
            return summary
            
        except Exception as e:
            summary['errors'].append(str(e))
            logger.error(f"Data ingestion pipeline failed: {e}")
            raise
            
        finally:
            # Clean up connections
            if self.db_connection:
                self.db_connection.close()
                logger.info("Database connection closed")
    
    def _export_summary(self, summary: Dict[str, Any]):
        """Export ingestion summary to JSON file."""
        # Use custom output file if provided
        if self.output_file:
            output_file = Path(self.output_file)
            output_file.parent.mkdir(parents=True, exist_ok=True)
        else:
            # Use default output directory and filename
            output_dir = Path(self.config.get('output_settings', {}).get('output_dir', 'outputs'))
            output_dir.mkdir(parents=True, exist_ok=True)
            
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            
            # Use different filename for dry run mode
            if summary.get('dry_run', False):
                output_file = output_dir / f"dry_run_extraction_{timestamp}.json"
            else:
                output_file = output_dir / f"ingestion_summary_{timestamp}.json"
        
        try:
            with open(output_file, 'w') as f:
                json.dump(summary, f, indent=2, default=str)
            logger.info(f"Results exported to: {output_file}")
            
            # Log summary of what was exported
            if summary.get('dry_run', False):
                total_docs = sum(site.get('extracted_count', 0) for site in summary.get('sites', []))
                logger.info(f"Dry run completed: {total_docs} documents extracted from {len(summary.get('sites', []))} sites")
                logger.info(f"Full extraction results saved to: {output_file}")
            
        except Exception as e:
            logger.error(f"Failed to export summary: {e}")


def main():
    """Main entry point for the data ingestion script."""
    # Load environment variables from .env file
    load_dotenv()
    
    parser = argparse.ArgumentParser(
        description='SharePoint Data Ingestion Pipeline'
    )
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Run extraction only, without database operations'
    )
    parser.add_argument(
        '--output-file',
        type=str,
        help='Custom output file path for JSON results (default: auto-generated in outputs/)'
    )
    
    args = parser.parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    try:
        # Initialize and run pipeline
        pipeline = DataIngestionPipeline('config/sites_config.json', output_file=args.output_file)
        
        results = pipeline.run(dry_run=args.dry_run)
        
        # Exit with appropriate code
        if results.get('errors'):
            sys.exit(1)
        else:
            sys.exit(0)
            
    except KeyboardInterrupt:
        logger.info("Data ingestion interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()