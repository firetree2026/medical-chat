import argparse
from pathlib import Path

from langchain_community.document_loaders import TextLoader
from langchain_community.embeddings import HuggingFaceBgeEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_text_splitters import RecursiveCharacterTextSplitter


BASE_DIR = Path(__file__).resolve().parent
KNOWLEDGE_FILE = BASE_DIR / "knowledge.txt"
CHROMA_DB_DIR = BASE_DIR / "chroma_db"
KNOWLEDGE_COLLECTION_NAME = "medical_knowledge"


def parse_args():
    parser = argparse.ArgumentParser(description="将 knowledge.txt 构建为医学知识 RAG 向量库")
    parser.add_argument("--reset", action="store_true", help="重建前先清空已有知识库 collection")
    return parser.parse_args()


def load_embeddings():
    return HuggingFaceBgeEmbeddings(
        model_name="BAAI/bge-small-zh-v1.5",
        encode_kwargs={"normalize_embeddings": True},
    )


def build_knowledge_rag(reset: bool = False):
    if not KNOWLEDGE_FILE.exists():
        raise FileNotFoundError(f"未找到知识库文件: {KNOWLEDGE_FILE}")

    print("1. 正在加载 knowledge.txt 医学知识...")
    loader = TextLoader(str(KNOWLEDGE_FILE), encoding="utf-8")
    docs = loader.load()

    print("2. 正在进行文本切片...")
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=450,
        chunk_overlap=80,
        separators=["\n\n", "\n", "。", "；", "，", " "],
    )
    chunks = splitter.split_documents(docs)
    print(f"共切分得到 {len(chunks)} 个知识片段。")

    print("3. 正在加载中文 Embedding 模型...")
    embeddings = load_embeddings()

    if reset:
        print("4. 正在清空旧的 medical_knowledge collection...")
        try:
            old_store = Chroma(
                collection_name=KNOWLEDGE_COLLECTION_NAME,
                persist_directory=str(CHROMA_DB_DIR),
                embedding_function=embeddings,
            )
            old_store.delete_collection()
        except Exception as exc:
            print(f"旧 collection 清理提示: {exc}")

    print("5. 正在写入 Chroma 向量库...")
    vectordb = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=str(CHROMA_DB_DIR),
        collection_name=KNOWLEDGE_COLLECTION_NAME,
    )
    try:
        vectordb.persist()
    except Exception:
        pass

    print("")
    print("医学知识 RAG 构建完成。")
    print(f"知识文件: {KNOWLEDGE_FILE}")
    print(f"向量目录: {CHROMA_DB_DIR}")
    print(f"collection: {KNOWLEDGE_COLLECTION_NAME}")
    print("")



if __name__ == "__main__":
    args = parse_args()
    build_knowledge_rag(reset=args.reset)
