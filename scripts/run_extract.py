import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.services.alias_service import AliasService
from app.services.clean_service import CleanService
from app.services.extractor_service import ExtractorService
from app.services.loader_service import LoaderService
from app.services.validator_service import ValidatorService


def main() -> None:
    loader = LoaderService()
    cleaner = CleanService()
    validator = ValidatorService()

    alias_rows = loader.load_seed_aliases()
    alias_service = AliasService(alias_rows)
    extractor = ExtractorService(alias_service=alias_service)

    docs = cleaner.clean_documents(loader.load_main_documents())
    if not docs:
        print("no documents loaded")
        return

    sample = extractor.extract(docs[0])
    ok, errors = validator.validate(sample)
    print({"doc_id": sample.doc_id, "valid": ok, "errors": errors, "entities": len(sample.entities), "relations": len(sample.relations)})


if __name__ == "__main__":
    main()
