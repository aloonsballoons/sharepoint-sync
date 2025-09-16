"""
Database management module for SharePoint synchronization.

This module contains utilities for database schema generation.
"""

from .generate_table_ddl import generate_table_ddl

__all__ = ['generate_table_ddl']