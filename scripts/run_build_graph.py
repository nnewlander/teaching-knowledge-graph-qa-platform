import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.services.alias_service import AliasService
from app.services.clean_service import CleanService
from app.services.extractor_service import ExtractorService
from app.services.graph_service import GraphService
from app.services.loader_service import LoaderService
from app.services.validator_service import ValidatorService


def main() -> None:
    loader = LoaderService()
    cleaner = CleanService()
    validator = ValidatorService()
    graph_service = GraphService()

    alias_rows = loader.load_seed_aliases()
    alias_service = AliasService(alias_rows)
    extractor = ExtractorService(alias_service=alias_service)

    docs = cleaner.clean_documents(loader.load_main_documents())

    success = 0
    for doc in docs:
        result = extractor.extract(doc)
        ok, _ = validator.validate(result)
        if ok:
            graph_service.upsert_extraction(result)
            success += 1

    graph_service.close()
    print({"total_docs": len(docs), "success_docs": success})


if __name__ == "__main__":
    main()
