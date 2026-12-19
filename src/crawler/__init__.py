"""Index-driven raw evidence re-crawler.

The crawler only reads an explicit source index and writes an explicit independent
output directory. It does not build, rewrite, or filter benchmark records.
"""

from crawler.core import CrawlerError, build_plan, crawl, load_index

__all__ = ["CrawlerError", "build_plan", "crawl", "load_index"]
