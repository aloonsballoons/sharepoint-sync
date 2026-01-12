"""
Generate DDL for creating tables based on sites_config.json
 """

import json
import sys
import logging
from pathlib import Path
from typing import List, Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def generate_table_ddl(table_name: str, description: Optional[str] = None) -> str:
    """
    Generate DDL for creating a table with the specified name.
    
    Args:
        table_name: Name of the table to create
        description: Optional description for the table
        
    Returns:
        DDL SQL string
    """
    logger.debug(f"Generating DDL for table: {table_name}")

    ddl = f"""-- DDL for creating {table_name} table
-- Table to store documents extracted from SharePoint

CREATE TABLE IF NOT EXISTS "{table_name}" (
    -- Primary key
    id SERIAL PRIMARY KEY,
    
    -- Document identification
    document_id TEXT NOT NULL,
    title TEXT,
    
    -- Document metadata
    source TEXT,
    url TEXT,
    
    -- Timestamps
    created_at TIMESTAMP,
    modified_at TIMESTAMP,
    deleted_at TIMESTAMP,
    
    -- Document content
    content TEXT,

    created_by TEXT,
    
    -- Indexes for common queries
    CONSTRAINT "{table_name}_unique_document_id" UNIQUE (document_id)
);

-- Create indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_{table_name}_document_id ON "{table_name}"(document_id);
CREATE INDEX IF NOT EXISTS idx_{table_name}_title ON "{table_name}"(title);
CREATE INDEX IF NOT EXISTS idx_{table_name}_source ON "{table_name}"(source);
CREATE INDEX IF NOT EXISTS idx_{table_name}_created_at ON "{table_name}"(created_at);
CREATE INDEX IF NOT EXISTS idx_{table_name}_modified_at ON "{table_name}"(modified_at);
CREATE INDEX IF NOT EXISTS idx_{table_name}_deleted_at ON "{table_name}"(deleted_at) WHERE deleted_at IS NOT NULL;

-- Add a GIN index for full-text search on content
CREATE INDEX IF NOT EXISTS idx_{table_name}_content_gin ON "{table_name}" USING GIN (to_tsvector('english', content));

-- Add trigger to automatically update modified_at timestamp
CREATE OR REPLACE FUNCTION update_{table_name}_modified_at()
RETURNS TRIGGER AS $$
BEGIN
    -- Use UTC+10 (AEST) for modified_at timestamp, remove microseconds
    NEW.modified_at = (CURRENT_TIMESTAMP + INTERVAL '10 hours')::timestamp(0);
    RETURN NEW;
END;
$$ language 'plpgsql';

DROP TRIGGER IF EXISTS update_{table_name}_modified_at_trigger ON "{table_name}";
CREATE TRIGGER update_{table_name}_modified_at_trigger 
    BEFORE UPDATE ON "{table_name}" 
    FOR EACH ROW 
    EXECUTE FUNCTION update_{table_name}_modified_at();

-- Enable Row Level Security (RLS)
ALTER TABLE "{table_name}" ENABLE ROW LEVEL SECURITY;

-- Create RLS policy for all users (standard PostgreSQL)
DROP POLICY IF EXISTS "{table_name}_access_policy" ON "{table_name}";
CREATE POLICY "{table_name}_access_policy" ON "{table_name}"
    FOR ALL
    TO public
    USING (true)
    WITH CHECK (true);
"""

    # Add table comment if description provided
    if description:
        ddl += f"\n-- Add comments for documentation\nCOMMENT ON TABLE \"{table_name}\" IS '{description}';"

    ddl += f"""
COMMENT ON COLUMN \"{table_name}\".id IS 'Auto-incrementing primary key';
COMMENT ON COLUMN \"{table_name}\".document_id IS 'Unique identifier for the document from SharePoint';
COMMENT ON COLUMN \"{table_name}\".title IS 'Document title';
COMMENT ON COLUMN \"{table_name}\".source IS 'Source system or site where document originated';
COMMENT ON COLUMN \"{table_name}\".url IS 'SharePoint URL for the document';
COMMENT ON COLUMN \"{table_name}\".created_at IS 'Timestamp when record was created in database';
COMMENT ON COLUMN \"{table_name}\".modified_at IS 'Timestamp when record was last modified';
COMMENT ON COLUMN \"{table_name}\".deleted_at IS 'Soft delete timestamp - null if not deleted';
COMMENT ON COLUMN \"{table_name}\".content IS 'Extracted text content from the document';

-- RLS Policy Comments
COMMENT ON POLICY "{table_name}_access_policy" ON \"{table_name}\" IS 'Allows all users to access all rows';"""

    logger.debug(f"DDL generation complete for table: {table_name}")
    return ddl


def main() -> int:
    """
    Read sites_config.json and generate DDL for all configured tables.
    
    Returns:
        Exit code (0 for success, 1 for error)
    """
    try:
        # Set up verbose logging if requested
        if '--verbose' in sys.argv or '-v' in sys.argv:
            logging.getLogger().setLevel(logging.DEBUG)
            logger.debug("Verbose logging enabled")

        # Path to config file
        config_path = Path(__file__).parent.parent / "config" / "sites_config.json"
        logger.info(f"Reading configuration from: {config_path}")

        if not config_path.exists():
            logger.error(f"Config file not found at {config_path}")
            return 1

        # Read config
        try:
            with open(config_path, 'r') as f:
                config = json.load(f)
            logger.info("Configuration loaded successfully")
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON config: {e}")
            return 1
        except Exception as e:
            logger.error(f"Failed to read config file: {e}")
            return 1

        # Generate DDL for each site's table
        generated_files: List[Path] = []
        sites = config.get('sites', [])

        if not sites:
            logger.warning("No sites configured in sites_config.json")
            return 0

        logger.info(f"Processing {len(sites)} site(s)")

        for i, site in enumerate(sites, 1):
            site_name = site.get('name', f'Site {i}')
            logger.debug(f"Processing site: {site_name}")

            table_config = site.get('table_config', {})
            table_name = table_config.get('target_table')

            if not table_name:
                logger.warning(f"No target_table specified for site: {site_name}")
                continue

            description = table_config.get('description', f"Documents from {site_name}")
            logger.info(f"Generating DDL for table '{table_name}' (site: {site_name})")

            try:
                # Generate DDL
                ddl = generate_table_ddl(table_name, description)

                # Write to file
                output_file = Path(__file__).parent / f"create_{table_name}_table.sql"
                with open(output_file, 'w') as f:
                    f.write(ddl)

                generated_files.append(output_file)
                logger.info(f"Successfully generated DDL file: {output_file}")

            except Exception as e:
                logger.error(f"Failed to generate DDL for table '{table_name}': {e}")
                continue

        # Summary
        if not generated_files:
            logger.warning("No DDL files were generated")
            return 0
        else:
            logger.info(f"Successfully generated {len(generated_files)} DDL file(s)")
            logger.info("To create the tables in your database, run:")
            for file in generated_files:
                logger.info(f"  psql -d your_database -f {file}")
            return 0

    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())


    