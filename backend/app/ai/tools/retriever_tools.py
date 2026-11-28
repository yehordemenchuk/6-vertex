from langchain_classic.vectorstores import faiss
from langchain_community.docstore import InMemoryDocstore
from langchain_core.tools import create_retriever_tool

from werkzeug.datastructures import FileStorage

from app.logger import logger

from langchain_community.vectorstores import FAISS

from langchain_huggingface.embeddings import HuggingFaceEmbeddings

from app.config import Config

import os

from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
import logging

K_VALUE = 3

SIZE = 1000

OVERLAP = 200

DOCS_ROOT = 'docs'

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
            all_docs.extend(self.load_doc(file))

        return all_docs

    def load_doc(self, file: str):
        logger.info(f'Loading file {file}...')

        file_path = os.path.join(DOCS_ROOT, file)

        loader = (PyPDFLoader(file_path) if file.endswith(".pdf") else (TextLoader(file_path)
                                                                        if file.endswith(".txt") else None))
        if not loader:
            return

        docs = loader.load()

        split_docs = self.splitter.split_documents(docs)

        logger.info("Loading finished.")

        return split_docs

    def add_doc(self, file: FileStorage):
        file_name = file.filename

        file_path = os.path.join(DOCS_ROOT, file_name)

        file.save(file_path)

        docs = self.load_doc(file_name)

        self.docs.extend(docs)

        self.db.add_documents(docs)

    def get_db(self):
        logger.info('Loading docs to FAISS')

        embeddings = HuggingFaceEmbeddings(model_name=Config.EMBEDDINGS_MODEL_NAME)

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
        return self.db.as_retriever()

retriever_tool = create_retriever_tool(
    retriever=RetrieverUtil().get_retriever(),
    name="knowledge_base",
    description="Use this tool to search internal company documents, product specs, FAQs, pricing, and capabilities. Use this ONLY for company-specific information, NOT for general market research or external analysis."
)
