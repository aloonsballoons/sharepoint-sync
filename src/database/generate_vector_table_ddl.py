"""
Generate DDL for creating vector tables based on sites_config.json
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


def generate_vector_table_ddl(table_name: str, description: Optional[str] = None) -> str:
    """
    Generate DDL for creating a vector table with the specified name.
    
    Args:
        table_name: Name of the table to create (will have _hybrid_vectors appended)
        description: Optional description for the table
        
    Returns:
        DDL SQL string
    """
    logger.debug(f"Generating vector DDL for table: {table_name}")
    
    # Append _hybrid_vectors to the table name
    vector_table_name = f"{table_name}_hybrid_vectors"
    
    ddl = f"""-- DDL for creating {vector_table_name} table
-- Table to store vector embeddings and full-text search data for hybrid search

CREATE TABLE IF NOT EXISTS "{vector_table_name}" (
    -- Primary key
    id SERIAL PRIMARY KEY,
    
    -- Document content
    content TEXT,
    
    -- Metadata as JSONB
    metadata JSONB,
    
    -- Full-text search vector (generated column)
    fts TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
    
    -- Vector embedding (1536 dimensions for OpenAI embeddings)
    embedding VECTOR(1536)
);

-- Create GIN index for full-text search
CREATE INDEX IF NOT EXISTS idx_{vector_table_name}_fts ON "{vector_table_name}" USING gin (fts);

-- Create HNSW index for vector similarity search
CREATE INDEX IF NOT EXISTS idx_{vector_table_name}_embedding ON "{vector_table_name}" USING hnsw (embedding vector_ip_ops);

-- Create hybrid search function
CREATE OR REPLACE FUNCTION search_{vector_table_name}_hybrid (
    query_text       TEXT,
    query_embedding  VECTOR(1536),
    match_count      INT,
    full_text_weight FLOAT DEFAULT 1,
    semantic_weight  FLOAT DEFAULT 1,
    rrf_k            INT   DEFAULT 50
)
RETURNS SETOF "{vector_table_name}"
AS $$
  WITH full_text AS (
    SELECT id,
           ROW_NUMBER() OVER (ORDER BY ts_rank_cd(fts, websearch_to_tsquery(query_text)) DESC) AS rank_ix
    FROM   "{vector_table_name}"
    WHERE  fts @@ websearch_to_tsquery(query_text)
    ORDER  BY rank_ix
    LIMIT  LEAST(match_count, 30) * 2
  ),
  semantic AS (
    SELECT id,
           ROW_NUMBER() OVER (ORDER BY embedding <#> query_embedding) AS rank_ix
    FROM   "{vector_table_name}"
    ORDER  BY rank_ix
    LIMIT  LEAST(match_count, 30) * 2
  )
  SELECT d.*
  FROM   full_text
  FULL   OUTER JOIN semantic ON full_text.id = semantic.id
  JOIN   "{vector_table_name}" AS d ON d.id = COALESCE(full_text.id, semantic.id)
  ORDER BY
    COALESCE(1.0 / (rrf_k + full_text.rank_ix), 0) * full_text_weight +
    COALESCE(1.0 / (rrf_k + semantic.rank_ix), 0) * semantic_weight
    DESC
  LIMIT  LEAST(match_count, 30);
$$ LANGUAGE SQL;

-- Enable Row Level Security (RLS)
ALTER TABLE "{vector_table_name}" ENABLE ROW LEVEL SECURITY;

-- Create RLS policy for all users (standard PostgreSQL)
DROP POLICY IF EXISTS "{vector_table_name}_access_policy" ON "{vector_table_name}";
CREATE POLICY "{vector_table_name}_access_policy" ON "{vector_table_name}"
    FOR ALL
    TO public
    USING (true)
    WITH CHECK (true);
"""

    # Add table comment if description provided
    if description:
        ddl += f"\n-- Add comments for documentation\nCOMMENT ON TABLE \"{vector_table_name}\" IS '{description} - Vector embeddings and hybrid search';"

    ddl += f"""
COMMENT ON COLUMN "{vector_table_name}".id IS 'Auto-incrementing primary key';
COMMENT ON COLUMN "{vector_table_name}".content IS 'Document content for full-text search';
COMMENT ON COLUMN "{vector_table_name}".metadata IS 'Additional metadata stored as JSONB';
COMMENT ON COLUMN "{vector_table_name}".fts IS 'Generated full-text search vector for English text';
COMMENT ON COLUMN "{vector_table_name}".embedding IS 'Vector embedding (1536 dimensions) for semantic search';

-- Function Comments
COMMENT ON FUNCTION search_{vector_table_name}_hybrid IS 'Hybrid search function combining full-text and semantic search using RRF (Reciprocal Rank Fusion)';

-- RLS Policy Comments
COMMENT ON POLICY "{vector_table_name}_access_policy" ON "{vector_table_name}" IS 'Allows all users to access all rows';"""

    logger.debug(f"Vector DDL generation complete for table: {vector_table_name}")
    return ddl


def main() -> int:
    """
    Read sites_config.json and generate DDL for all configured vector tables.
    
    Returns:
        Exit code (0 for success, 1 for error)
    """
    try:
        # Set up verbose logging if requested
        if '--verbose' in sys.argv or '-v' in sys.argv:
            logging.getLogger().setLevel(logging.DEBUG)
            logger.debug("Verbose logging enabled")

        # Path to config file
        config_path = Path(__file__).parent.parent.parent / "config" / "sites_config.json"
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

        # Generate DDL for each site's vector table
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

            description = table_config.get('description', f"Vector embeddings from {site_name}")
            logger.info(f"Generating vector DDL for table '{table_name}_hybrid_vectors' (site: {site_name})")

            try:
                # Generate DDL
                ddl = generate_vector_table_ddl(table_name, description)

                # Write to file
                output_file = Path(__file__).parent / f"create_{table_name}_hybrid_vectors_table.sql"
                with open(output_file, 'w') as f:
                    f.write(ddl)

                generated_files.append(output_file)
                logger.info(f"Successfully generated vector DDL file: {output_file}")

            except Exception as e:
                logger.error(f"Failed to generate vector DDL for table '{table_name}': {e}")
                continue

        # Summary
        if not generated_files:
            logger.warning("No vector DDL files were generated")
            return 0
        else:
            logger.info(f"Successfully generated {len(generated_files)} vector DDL file(s)")
            logger.info("To create the vector tables in your database, run:")
            for file in generated_files:
                logger.info(f"  psql -d your_database -f {file}")
            logger.info("\nNote: Make sure you have the pgvector extension installed:")
            logger.info("  CREATE EXTENSION IF NOT EXISTS vector;")
            return 0

    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())