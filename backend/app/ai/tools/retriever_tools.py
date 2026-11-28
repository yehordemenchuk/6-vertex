import json
import os

import faiss
from langchain_community.docstore import InMemoryDocstore
from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_community.vectorstores import FAISS
from langchain_core.prompts import PromptTemplate
from langchain_core.tools import create_retriever_tool
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from werkzeug.datastructures import FileStorage

from app.config import Config
from app.logger import logger

K_VALUE = 4

SIZE = 1000

OVERLAP = 200

DOCS_ROOT = 'docs'

# Texts per embeddings request (keeps each request to Perun small)
EMBEDDING_BATCH_SIZE = 64

SOURCES_FILE = os.path.join(DOCS_ROOT, 'sources.json')

META_FIELDS = ("title", "url", "last_updated", "attribution", "authority", "kind")

# Every chunk handed to the agent starts with its source, so the agent can cite the exact URL
# and verify() can match it back to sources.json.
DOCUMENT_PROMPT = PromptTemplate.from_template(
    "Source: {title}\nURL: {url}\nUpdated: {last_updated}\nAuthority: {authority}\n\n{page_content}"
)

def normalize_url(url: str) -> str:
    return (url or "").strip().rstrip("/")

def load_sources_meta() -> dict[str, dict]:
    if not os.path.exists(SOURCES_FILE):
        logger.warning(f'{SOURCES_FILE} not found, knowledge base documents will not be loaded')
        return {}

    with open(SOURCES_FILE, 'r', encoding='utf-8') as f:
        raw = json.load(f)

    return {file: {field: str(meta.get(field, "") or "") for field in META_FIELDS} for file, meta in raw.items()}

# file name -> metadata
SOURCES_META = load_sources_meta()

# normalized url -> metadata (used by verify() to overwrite what the model wrote)
KB_SOURCES_BY_URL = {normalize_url(meta["url"]): meta for meta in SOURCES_META.values() if meta["url"]}

class RetrieverUtil:
    def __init__(self):
        self.splitter = RecursiveCharacterTextSplitter(chunk_size=SIZE, chunk_overlap=OVERLAP)

        self.docs = self.load_docs()

        self.db = self.get_db()

    def load_docs(self):
        all_docs = []

        if not os.path.exists(DOCS_ROOT):
            return all_docs

        for file in os.listdir(DOCS_ROOT):
            if file == os.path.basename(SOURCES_FILE):
                continue

            # Only documents with metadata in sources.json are used: no receipt, no document
            if file not in SOURCES_META:
                logger.warning(f'Skipping {file}: no entry in {SOURCES_FILE}')
                continue

            all_docs.extend(self.load_doc(file, SOURCES_META[file]))

        return all_docs

    def load_doc(self, file: str, meta: dict):
        logger.info(f'Loading file {file}...')

        file_path = os.path.join(DOCS_ROOT, file)

        if file.endswith(".pdf"):
            loader = PyPDFLoader(file_path)
        elif file.endswith(".txt"):
            loader = TextLoader(file_path, encoding="utf-8")
        else:
            return []

        split_docs = self.splitter.split_documents(loader.load())

        for doc in split_docs:
            doc.metadata.update(meta)

        logger.info("Loading finished.")

        return split_docs

    def add_doc(self, file: FileStorage, meta: dict):
        file_name = file.filename

        file.save(os.path.join(DOCS_ROOT, file_name))

        meta = {field: str(meta.get(field, "") or "") for field in META_FIELDS}

        docs = self.load_doc(file_name, meta)

        self.docs.extend(docs)

        self.db.add_documents(docs)

        if meta["url"]:
            KB_SOURCES_BY_URL[normalize_url(meta["url"])] = meta

    def get_db(self):
        logger.info('Loading docs to FAISS')

        # bge-m3 on Perun (OpenAI-compatible API, same endpoint and key as the chat model): multilingual,
        # so sk/uk questions can match the English documents.
        # check_embedding_ctx_length=False: send plain text; by default LangChain sends tiktoken token ids,
        # which only OpenAI's own API accepts.
        embeddings = OpenAIEmbeddings(
            model=Config.EMBEDDINGS_MODEL_NAME,
            base_url=Config.OPENAI_API_BASE,
            api_key=Config.OPENAI_API_KEY,
            check_embedding_ctx_length=False,
            chunk_size=EMBEDDING_BATCH_SIZE,
        )

        if not self.docs:
            logger.warning('docs/ is empty, starting with an empty knowledge base')

            dim = len(embeddings.embed_query("init"))

            return FAISS(
                embedding_function=embeddings,
                index=faiss.IndexFlatL2(dim),
                docstore=InMemoryDocstore(),
                index_to_docstore_id={},
            )

        return FAISS.from_documents(self.docs, embeddings)

    def get_retriever(self):
        return self.db.as_retriever(search_kwargs={"k": K_VALUE})

retriever_tool = create_retriever_tool(
    retriever=RetrieverUtil().get_retriever(),
    name="knowledge_base",
    description=(
        "Search the curated knowledge base: EU passenger rights law (Regulation 261/2004, "
        "Regulation 2026/2202 that amends it from 23 October 2027, Regulation 1107/2006 on reduced mobility) "
        "and information about the airports in the knowledge base (opening hours, services). "
        "Each result names its airport; use it only for that airport. "
        "Use it FIRST for airport facts and passenger rights. "
        "Each result starts with Source, URL, Updated and Authority lines: cite exactly that URL."
    ),
    document_prompt=DOCUMENT_PROMPT,
)
