# Component Methods — Innovaccer Product Copilot

**Generated**: 2026-03-18
**Phase**: INCEPTION — Application Design
**Note**: Detailed business rules and logic are defined in Functional Design (Construction phase, per unit).

---

## COMP-01: JIRA Connector

```python
class JiraConnector:
    def __init__(self, base_url: str, api_token: str, ipd_project: str, jsd_project: str): ...

    def fetch_ideas(self, since: datetime | None = None) -> list[RawSignal]:
        """Fetch Jira Ideas (IPD) updated since last run. Returns normalized RawSignal list."""

    def fetch_jsd_tickets(self, since: datetime | None = None) -> list[RawSignal]:
        """Fetch JSD tickets updated since last run. Returns normalized RawSignal list."""

    def run(self) -> IngestionResult:
        """Execute full JIRA ingestion: fetch ideas + tickets, write to DB, update freshness."""

    def _normalize(self, raw: dict, source_type: str) -> RawSignal:
        """Map JIRA API response fields to standard RawSignal schema."""

    def _handle_rate_limit(self, response: Response) -> None:
        """Apply exponential backoff on HTTP 429."""
```

---

## COMP-02: Salesforce Connector

```python
class SalesforceConnector:
    def __init__(self, instance_url: str, client_id: str, client_secret: str): ...

    def authenticate(self) -> str:
        """Obtain OAuth2 access token. Refresh if expired."""

    def fetch_closed_lost_opportunities(self, since: datetime | None = None) -> list[RawSignal]:
        """Query Opportunity records (Stage=Closed Lost) via SOQL. Returns normalized RawSignal list."""

    def fetch_account_mappings(self) -> list[AccountMapping]:
        """Fetch brand-to-solution mapping from Salesforce Account records."""

    def run(self) -> IngestionResult:
        """Execute full Salesforce ingestion: authenticate, fetch, write to DB, update freshness."""

    def _normalize(self, raw: dict) -> RawSignal:
        """Map Salesforce Opportunity fields to standard RawSignal schema."""
```

---

## COMP-03: KLAS Connector

```python
class KlasConnector:
    def __init__(self, config: KlasConfig): ...

    def fetch_verbatims(self, since: datetime | None = None) -> list[RawSignal]:
        """Fetch KLAS feedback verbatims via web scraping or export. Returns normalized RawSignal list."""

    def run(self) -> IngestionResult:
        """Execute full KLAS ingestion: fetch verbatims, write to DB, update freshness."""

    def _parse_export(self, file_path: str) -> list[dict]:
        """Parse KLAS export file (CSV/JSON) into raw records."""

    def _scrape(self, target_url: str) -> list[dict]:
        """Web scrape KLAS feedback page into raw records."""

    def _normalize(self, raw: dict) -> RawSignal:
        """Map KLAS fields to standard RawSignal schema."""
```

---

## COMP-04: Confluence Connector

```python
class ConfluenceConnector:
    def __init__(self, base_url: str, api_token: str, target_page_ids: list[str]): ...

    def fetch_pages(self, since: datetime | None = None) -> list[RawDocument]:
        """Fetch configured Confluence pages; skip if version unchanged since last run."""

    def run(self) -> IngestionResult:
        """Execute full Confluence ingestion: fetch pages, convert to text, write to DB, update freshness."""

    def _convert_to_text(self, adf_content: dict) -> str:
        """Convert Atlassian Document Format (ADF) content to plain text/markdown."""

    def _normalize(self, raw: dict) -> RawDocument:
        """Map Confluence page fields to standard RawDocument schema."""
```

---

## COMP-05: Google Drive Connector

```python
class GoogleDriveConnector:
    def __init__(self, service_account_key_path: str, folder_ids: dict[str, str]): ...

    def list_files(self, folder_id: str) -> list[DriveFile]:
        """List files in a Google Drive folder; detect modified files since last run."""

    def fetch_documents(self, since: datetime | None = None) -> list[RawDocument]:
        """Fetch all new/updated documents across configured folders. Returns normalized RawDocument list."""

    def run(self) -> IngestionResult:
        """Execute full Google Drive ingestion: list, fetch, normalize, write to DB, update freshness."""

    def _export_doc(self, file_id: str, mime_type: str) -> str:
        """Export Google Doc/Slide to plain text; download PDF as-is."""

    def _normalize(self, raw: DriveFile, content: str) -> RawDocument:
        """Map Drive file metadata + content to standard RawDocument schema."""
```

---

## COMP-06: Ingestion Scheduler

```python
class IngestionScheduler:
    def __init__(self, connectors: list[BaseConnector], enrichment_service: EnrichmentService): ...

    def start(self) -> None:
        """Start APScheduler with daily job configured for all connectors."""

    def run_all(self) -> PipelineRunResult:
        """Execute all connectors sequentially, then trigger enrichment pipeline."""

    def run_source(self, source_name: str) -> IngestionResult:
        """Execute a single connector by source name (for manual refresh)."""

    def is_rate_limited(self, source_name: str) -> bool:
        """Check if a manual refresh is rate-limited (max 1 per source per 10 min)."""

    def get_run_status(self, source_name: str) -> IngestionRunStatus:
        """Return latest ingestion run status for a given source."""
```

---

## COMP-07: Bug/Enhancement Classifier

```python
class BugEnhancementClassifier:
    def __init__(self, llm_service: LLMService): ...

    def classify_batch(self, signals: list[RawSignal]) -> list[ClassificationResult]:
        """Classify a batch of signals. Returns label + confidence per signal."""

    def classify_single(self, signal: RawSignal) -> ClassificationResult:
        """Classify a single signal. Returns ClassificationResult with label and confidence score."""

    def apply_override(self, signal_id: str, label: str, override_by: str) -> None:
        """Persist a human classification override. Prevents re-classification on next run."""

    def get_review_queue(self, limit: int = 50) -> list[RawSignal]:
        """Return signals flagged for human review (confidence < 0.7)."""
```

---

## COMP-08: Product Mapper

```python
class ProductMapper:
    def __init__(self, llm_service: LLMService, taxonomy_path: str): ...

    def map_batch(self, signals: list[ClassifiedSignal]) -> list[MappingResult]:
        """Map a batch of classified signals to product areas. Returns product tags + confidence."""

    def map_single(self, signal: ClassifiedSignal) -> MappingResult:
        """Map a single signal to one or more product areas from the taxonomy."""

    def reload_taxonomy(self) -> None:
        """Reload product taxonomy from config file (supports hot-reload)."""

    def get_unassigned(self, limit: int = 50) -> list[ClassifiedSignal]:
        """Return signals tagged as Unassigned (confidence < 0.6) for human review."""
```

---

## COMP-09: Theme Clusterer

```python
class ThemeClusterer:
    def __init__(self, llm_service: LLMService, milvus_indexer: MilvusIndexer): ...

    def cluster(self, signals: list[EnrichedSignal]) -> list[ClusterAssignment]:
        """Generate embeddings, run clustering, assign cluster IDs. Returns ClusterAssignment list."""

    def label_cluster(self, cluster_id: str, representative_signals: list[str]) -> str:
        """Generate a human-readable cluster label via LLM using representative signal texts."""

    def assign_to_existing(self, signal: EnrichedSignal) -> ClusterAssignment:
        """Assign a new signal to the nearest existing cluster or create a new one."""

    def get_clusters_by_product(self, product_area: str, min_signals: int = 3) -> list[ThemeCluster]:
        """Return clusters for a given product area filtered by minimum signal count."""
```

---

## COMP-10: Persona Extractor

```python
class PersonaExtractor:
    def __init__(self, llm_service: LLMService, persona_taxonomy_path: str): ...

    def extract_batch(self, signals: list[EnrichedSignal]) -> list[PersonaExtractionResult]:
        """Extract persona and topic tags from a batch of signals."""

    def extract_single(self, signal: EnrichedSignal) -> PersonaExtractionResult:
        """Extract referenced end-user personas and product topics from a single signal."""
```

---

## COMP-11: Sentiment Analyzer

```python
class SentimentAnalyzer:
    def __init__(self, llm_service: LLMService): ...

    def analyze_batch(self, signals: list[EnrichedSignal]) -> list[SentimentResult]:
        """Run sentiment analysis on a batch of signals. Returns label + score per signal."""

    def analyze_single(self, signal: EnrichedSignal) -> SentimentResult:
        """Assign sentiment label (Positive/Neutral/Negative) and score (0–1) to a signal."""

    def get_trend(self, product_area: str, quarters: int = 4) -> list[SentimentTrend]:
        """Return QoQ sentiment trend for a product area over N quarters."""
```

---

## COMP-12: Hybrid Search Engine

```python
class HybridSearchEngine:
    def __init__(self, llm_service: LLMService, milvus_indexer: MilvusIndexer): ...

    def search(self, query: str, filters: SearchFilters, top_k: int = 20) -> list[SearchResult]:
        """Execute hybrid search (semantic ANN + BM25). Returns ranked SearchResult list with source metadata."""

    def semantic_search(self, query_embedding: list[float], filters: SearchFilters, top_k: int) -> list[SearchResult]:
        """ANN vector search in Milvus with metadata filters."""

    def keyword_search(self, query: str, filters: SearchFilters, top_k: int) -> list[SearchResult]:
        """Full-text BM25 search in PostgreSQL with filters."""

    def fuse_results(self, semantic: list[SearchResult], keyword: list[SearchResult]) -> list[SearchResult]:
        """Merge and re-rank semantic and keyword results using Reciprocal Rank Fusion."""
```

---

## COMP-13: LLM Service

```python
class LLMService:
    def __init__(self, base_url: str, api_key: str): ...

    def classify(self, text: str) -> ClassificationResponse:
        """Call LLM for bug/enhancement/support classification."""

    def map_product(self, text: str, taxonomy: list[str]) -> MappingResponse:
        """Call LLM for product area mapping against given taxonomy."""

    def extract_personas_topics(self, text: str, persona_taxonomy: list[str]) -> ExtractionResponse:
        """Call LLM for persona and topic extraction."""

    def analyze_sentiment(self, text: str) -> SentimentResponse:
        """Call LLM for sentiment scoring."""

    def generate_embedding(self, text: str) -> list[float]:
        """Generate vector embedding for a given text."""

    def generate_cluster_label(self, representative_texts: list[str]) -> str:
        """Generate a human-readable cluster label from representative signal texts."""

    def synthesize(self, prompt_template: str, context_chunks: list[str], use_case: str) -> SynthesisResponse:
        """Call LLM with retrieved context for use-case-specific synthesis. Constrained to cited content only."""

    def _call_with_retry(self, payload: dict, max_retries: int = 3) -> dict:
        """Execute API call with exponential backoff on rate limit or transient errors."""
```

---

## COMP-14: Milvus Indexer

```python
class MilvusIndexer:
    def __init__(self, host: str, port: int): ...

    def index_signals(self, signals: list[EnrichedSignal]) -> IndexingResult:
        """Generate embeddings and upsert signal records into Milvus signals_index collection."""

    def index_documents(self, documents: list[EnrichedDocument]) -> IndexingResult:
        """Generate embeddings and upsert document chunks into Milvus documents_index collection."""

    def delete(self, source_ids: list[str]) -> None:
        """Remove vectors by source ID (used when source records are deleted)."""

    def search(self, query_embedding: list[float], filters: dict, top_k: int) -> list[MilvusResult]:
        """Execute ANN search with metadata filters. Returns top-K results."""

    def get_collection_stats(self) -> CollectionStats:
        """Return document count and index health stats for admin monitoring."""
```

---

## COMP-15: Citation Engine

```python
class CitationEngine:
    def __init__(self, db_session): ...

    def build_citations(self, search_results: list[SearchResult]) -> CitationBundle:
        """Build inline markers ([1], [2]…) and Sources section from search result metadata."""

    def validate_citations(self, citation_ids: list[str]) -> list[CitationValidationResult]:
        """Verify each cited source ID exists in the database. Mark deleted sources accordingly."""

    def format_sources_section(self, citations: list[Citation]) -> str:
        """Format the Sources section appended to each Copilot response."""
```

---

## COMP-16: Freshness Tracker

```python
class FreshnessTracker:
    def __init__(self, db_session): ...

    def record_refresh(self, source_name: str, timestamp: datetime, record_count: int) -> None:
        """Record a successful refresh for a data source."""

    def get_freshness(self, source_name: str) -> FreshnessStatus:
        """Return last refresh timestamp and staleness flag for a source."""

    def get_all_freshness(self) -> list[FreshnessStatus]:
        """Return freshness status for all configured sources (used by Admin Dashboard)."""

    def is_stale(self, source_name: str, threshold_hours: int = 24) -> bool:
        """Return True if source has not refreshed within threshold_hours."""
```

---

## COMP-17: FastAPI Application

```python
# api/main.py
app = FastAPI(title="Innovaccer Product Copilot")

# Middleware
app.add_middleware(SecurityHeadersMiddleware)   # SECURITY-04
app.add_middleware(StructuredLoggingMiddleware) # SECURITY-03
app.add_middleware(RequestSizeLimitMiddleware)  # SECURITY-05
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS)  # SECURITY-08

# Global error handler
@app.exception_handler(Exception)
async def global_error_handler(request, exc): ...  # SECURITY-15

# Routers
app.include_router(query_router, prefix="/query")
app.include_router(admin_router, prefix="/admin")
app.include_router(ingestion_router, prefix="/ingestion")
```

---

## COMP-18: Query Handlers

```python
class QueryRouter:
    def route(self, query: str) -> str:
        """Determine use case from query intent: synthesis | gap_detection | lost_deal | executive."""

class RoadmapSynthesisHandler:
    def handle(self, query: QueryRequest) -> QueryResponse:
        """Handle UC-01: retrieve signals, synthesize themes, return cited response."""

class RoadmapGapDetectionHandler:
    def handle(self, query: QueryRequest) -> QueryResponse:
        """Handle UC-02: compare demand signals against Jira Ideas, return gap assessment with citations."""

class LostDealAnalysisHandler:
    def handle(self, query: QueryRequest) -> QueryResponse:
        """Handle UC-03: retrieve lost deal signals from Salesforce, synthesize drivers with citations."""

class ExecutiveInsightHandler:
    def handle(self, query: QueryRequest) -> QueryResponse:
        """Handle UC-04: synthesize cross-source executive brief with citations."""
```

---

## COMP-19: Admin Service

```python
class AdminService:
    def get_sources_status(self) -> list[SourceStatus]:
        """Return all configured sources with freshness and latest ingestion run status."""

    def trigger_refresh(self, source_name: str) -> RefreshResult:
        """Trigger a manual ingestion refresh for a source. Enforces 10-minute rate limit."""

    def get_pipeline_metrics(self) -> PipelineMetrics:
        """Return enrichment success rate, record counts, avg run duration, Milvus doc count."""

    def get_review_queue(self) -> list[ReviewQueueItem]:
        """Return signals flagged for classification override review."""

    def submit_override(self, signal_id: str, label: str) -> None:
        """Persist a classification override for a specific signal."""
```
