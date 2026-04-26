import re

from app.config import get_settings
from app.schemas.document import SourceDocument
from app.schemas.extraction import EntityRef, ExtractionResult, RelationRef
from app.services.alias_service import AliasService


class ExtractorService:
    """Extractor supporting mock/rule/llm modes for KG pipeline."""

    def __init__(self, alias_service: AliasService | None = None, mode: str | None = None) -> None:
        settings = get_settings()
        self.alias_service = alias_service or AliasService()
        self.mode = (mode or settings.extraction_mode or "mock").lower()
        self.generic_terms = {
            "知识点",
            "课程",
            "章节",
            "工具",
            "语法",
            "场景",
            "建议",
            "结论",
            "能力",
            "内容",
            "本课",
            "本节",
            "本讲",
            "推荐",
            "常见错误",
            "常见误用",
        }
        self.noisy_prefixes = ("例如", "比如", "说明", "注意", "建议", "结论", "提示")
        self.prerequisite_forbidden_phrases = (
            "课堂讲法",
            "不要只回答怎么改",
            "使用方式",
            "教学建议",
            "教研结论",
            "课堂话术",
        )
        self.tool_forbidden_phrases = (
            "基础",
            "进阶",
            "入门",
            "模块",
            "课程",
            "章节",
            "主题",
            "教学",
            "Pygame入门",
            "Pygame进阶",
            "Python基础",
            "Python进阶",
            "Turtle绘图",
        )

    def extract(self, doc: SourceDocument) -> ExtractionResult:
        """Extract structured entities/relations from one document."""
        if self.mode == "rule":
            result = self._extract_rule(doc)
        elif self.mode == "llm":
            result = self._extract_llm(doc)
        else:
            result = self._extract_mock(doc)
        return self._post_process(result)

    def _extract_mock(self, doc: SourceDocument) -> ExtractionResult:
        entities: list[EntityRef] = []
        relations: list[RelationRef] = []

        root_entity_type = self._root_entity_type(doc.source_type)
        title_name = self.alias_service.normalize(doc.title or doc.doc_id)
        raw_title = (doc.title or doc.doc_id).strip()
        if raw_title and raw_title != title_name:
            entities.append(self._entity(doc, root_entity_type, raw_title))
            entities.append(self._entity(doc, root_entity_type, title_name))
            relations.append(self._relation(doc, "别名", raw_title, root_entity_type, title_name, root_entity_type))
        else:
            entities.append(self._entity(doc, root_entity_type, title_name))

        if doc.source_type in {"knowledge_page", "course_material", "teaching_research_doc"}:

            pre_match = re.search(r"前置[:：]\s*([^\n，。]+)", doc.content)
            if pre_match:
                pre_name = self.alias_service.normalize(pre_match.group(1).strip())
                entities.append(self._entity(doc, "知识点", pre_name))
                relations.append(self._relation(doc, "前置依赖", title_name, root_entity_type, pre_name, "知识点"))

            chapter_match = re.search(r"章节[:：]\s*([^\n，。]+)", doc.content)
            if chapter_match:
                chapter_name = self.alias_service.normalize(chapter_match.group(1).strip())
                entities.append(self._entity(doc, "课程章节", chapter_name))
                relations.append(self._relation(doc, "适用课程", title_name, root_entity_type, chapter_name, "课程章节"))

        if doc.source_type in {"error_note", "faq_entry"}:
            error_name = self.alias_service.normalize(doc.title or "未命名报错")
            entities.append(self._entity(doc, "报错类型", error_name))

            sentence = doc.content.split("。")[0].strip() or "参考错误说明逐步排查"
            solution_name = self.alias_service.normalize(f"解决方案:{sentence[:30]}")
            entities.append(self._entity(doc, "解决方案", solution_name))
            relations.append(self._relation(doc, "对应解决方案", error_name, "报错类型", solution_name, "解决方案"))

            possible_kp = re.search(r"知识点[:：]\s*([^\n，。]+)", doc.content)
            if possible_kp:
                kp_name = self.alias_service.normalize(possible_kp.group(1).strip())
                entities.append(self._entity(doc, "知识点", kp_name))
                relations.append(self._relation(doc, "导致", kp_name, "知识点", error_name, "报错类型"))

        return ExtractionResult(
            doc_id=doc.doc_id,
            source_type=doc.source_type,
            entities=entities,
            relations=relations,
            raw_text=doc.content,
        )

    def _extract_rule(self, doc: SourceDocument) -> ExtractionResult:
        # Rule mode extends mock mode with source-specific templates.
        result = self._extract_mock(doc)
        root_name = self.alias_service.normalize(doc.title or doc.doc_id)
        root_type = self._root_entity_type(doc.source_type)
        content = doc.content

        if doc.source_type == "knowledge_page":
            self._apply_knowledge_page_rules(doc, root_name, root_type, content, result)
        elif doc.source_type == "course_material":
            self._apply_course_material_rules(doc, root_name, root_type, content, result)
        elif doc.source_type == "teaching_research_doc":
            self._apply_teaching_research_rules(doc, root_name, root_type, content, result)
        elif doc.source_type == "faq_entry":
            self._apply_faq_entry_rules(doc, root_name, root_type, content, result)

        return result

    def _extract_llm(self, doc: SourceDocument) -> ExtractionResult:
        # Placeholder for real LLM integration; currently fallback to rule extraction.
        return self._extract_rule(doc)

    def _apply_knowledge_page_rules(
        self,
        doc: SourceDocument,
        root_name: str,
        root_type: str,
        content: str,
        result: ExtractionResult,
    ) -> None:
        pre_items = self._extract_values(content, ["前置知识", "前置依赖", "前置", "依赖"])
        self._append_items_with_relation(doc, result, root_name, root_type, pre_items, "知识点", "前置依赖")

        course_items = self._extract_values(content, ["适用课程", "适用章节", "课程", "章节"])
        self._append_items_with_relation(doc, result, root_name, root_type, course_items, "课程章节", "适用课程")

        tool_items = self._extract_values(content, ["关联工具", "工具", "API"])
        self._append_items_with_relation(doc, result, root_name, root_type, tool_items, "工具/API", "关联工具")

        syntax_items = self._extract_values(content, ["语法", "语法点", "关键语法"])
        self._append_items_with_relation(doc, result, root_name, root_type, syntax_items, "语法点", "包含")

        misuse_items = self._extract_misuse_values(content)
        self._append_items_with_relation(doc, result, root_name, root_type, misuse_items, "知识点", "常见误用")

        alias_items = self._extract_values(content, ["别名", "又称"])
        for alias_name in alias_items:
            result.entities.append(self._entity(doc, root_type, alias_name))
            result.relations.append(self._relation(doc, "别名", alias_name, root_type, root_name, root_type))

    def _apply_course_material_rules(
        self,
        doc: SourceDocument,
        root_name: str,
        root_type: str,
        content: str,
        result: ExtractionResult,
    ) -> None:
        chapter_items = self._extract_values(content, ["本讲", "本节", "本课主要讲", "章节", "课程目标"])
        self._append_items_with_relation(doc, result, root_name, root_type, chapter_items, "课程章节", "适用课程")

        tool_items = self._extract_values(content, ["工具/API", "工具", "API"])
        self._append_items_with_relation(doc, result, root_name, root_type, tool_items, "工具/API", "关联工具")

        scene_items = self._extract_values(content, ["课堂场景", "适用年级", "场景"])
        self._append_items_with_relation(doc, result, root_name, root_type, scene_items, "教学场景", "适用课程")

        syntax_items = self._extract_values(content, ["课后练习涉及", "语法", "知识点"])
        self._append_items_with_relation(doc, result, root_name, root_type, syntax_items, "语法点", "包含")

        error_items = self._extract_values(content, ["常见错误", "易错点"])
        self._append_items_with_relation(doc, result, root_name, root_type, error_items, "报错类型", "导致")

    def _apply_teaching_research_rules(
        self,
        doc: SourceDocument,
        root_name: str,
        root_type: str,
        content: str,
        result: ExtractionResult,
    ) -> None:
        pre_items = self._extract_values(content, ["前置能力", "前置知识"])
        self._append_items_with_relation(doc, result, root_name, root_type, pre_items, "知识点", "前置依赖")

        scene_items = self._extract_values(content, ["适用场景", "课堂建议", "推荐讲法"])
        self._append_items_with_relation(doc, result, root_name, root_type, scene_items, "教学场景", "适用课程")

        tool_items = self._extract_values(content, ["推荐工具", "工具", "API"])
        self._append_items_with_relation(doc, result, root_name, root_type, tool_items, "工具/API", "关联工具")

        misuse_items = self._extract_misuse_values(content)
        self._append_items_with_relation(doc, result, root_name, root_type, misuse_items, "知识点", "常见误用")

        conclusion_items = self._extract_values(content, ["教研结论"])
        self._append_items_with_relation(doc, result, root_name, root_type, conclusion_items, "知识点", "包含")

    def _apply_faq_entry_rules(
        self,
        doc: SourceDocument,
        root_name: str,
        root_type: str,
        content: str,
        result: ExtractionResult,
    ) -> None:
        # FAQ often mixes "问题+错误写法+注意事项", only keep concise misuse phrases.
        misuse_items = self._extract_misuse_values(content)
        self._append_items_with_relation(doc, result, root_name, root_type, misuse_items, "知识点", "常见误用")

    def _append_items_with_relation(
        self,
        doc: SourceDocument,
        result: ExtractionResult,
        root_name: str,
        root_type: str,
        values: list[str],
        entity_type: str,
        relation_type: str,
    ) -> None:
        kp_pool = self._knowledgepoint_candidate_pool(result)
        for value in values:
            if not self._is_valid_entity_candidate(entity_type, value):
                continue
            if relation_type == "前置依赖" and not self._is_confident_prerequisite_target(value, kp_pool):
                continue
            if not self._is_valid_relation_candidate(relation_type, root_type, entity_type, root_name, value):
                continue
            result.entities.append(self._entity(doc, entity_type, value))
            result.relations.append(self._relation(doc, relation_type, root_name, root_type, value, entity_type))

    def _knowledgepoint_candidate_pool(self, result: ExtractionResult) -> set[str]:
        pool = set()
        for entity in result.entities:
            if entity.entity_type != "知识点":
                continue
            name = self.alias_service.normalize_entity("知识点", entity.name).strip()
            if name:
                pool.add(name)
        return pool

    def _is_confident_prerequisite_target(self, value: str, kp_pool: set[str]) -> bool:
        text = (value or "").strip()
        if not text:
            return False
        if any(phrase in text for phrase in self.prerequisite_forbidden_phrases):
            return False
        if self._looks_like_sentence_or_code(text):
            return False
        if len(text) > 12:
            return False
        if re.search(r"[，,。！？!?；;:：]{2,}", text):
            return False
        normalized = self.alias_service.normalize_entity("知识点", text).strip()
        if normalized in kp_pool:
            return True
        # Keep only high-signal concise tokens when not in current candidate pool.
        return bool(re.fullmatch(r"[A-Za-z0-9\u4e00-\u9fff_]{2,8}", normalized))

    def _extract_values(self, text: str, keywords: list[str]) -> list[str]:
        values: list[str] = []
        for keyword in keywords:
            pattern = rf"{re.escape(keyword)}\s*[:：]\s*([^\n]+)"
            for match in re.findall(pattern, text):
                values.extend(self._split_candidates(match))
        return values

    def _extract_misuse_values(self, text: str) -> list[str]:
        patterns = [
            "常见误用",
            "易错点",
            "容易写成",
            "经常误写为",
            "常犯错误",
            "错误写法",
            "容易混淆",
            "不要写成",
            "注意不要",
        ]
        values: list[str] = []
        for keyword in patterns:
            # Label style: 常见误用: xxx、yyy
            label_pattern = rf"{re.escape(keyword)}\s*[:：]\s*([^\n]+)"
            for match in re.findall(label_pattern, text):
                values.extend(self._split_candidates(match))
            # Inline style: ... 不要写成 xxx ...
            inline_pattern = rf"{re.escape(keyword)}\s*([^\n，。；;]+)"
            for match in re.findall(inline_pattern, text):
                values.extend(self._split_candidates(match))
        dedup: list[str] = []
        for value in values:
            cleaned = value.strip()
            if cleaned and cleaned not in dedup:
                dedup.append(cleaned)
        return dedup[:50]

    @staticmethod
    def _split_candidates(raw_text: str) -> list[str]:
        # Split list-style values: 顿号/逗号/分号/斜杠/换行.
        pieces = re.split(r"[、,，;；/\n]+", raw_text)
        cleaned = []
        for piece in pieces:
            value = re.sub(r"^[\-*•\d\.\)\(]+", "", piece).strip()
            if not value or len(value) <= 1:
                continue
            if value.lower() in {"null", "none", "n/a", "todo"}:
                continue
            cleaned.append(value[:60])
        return cleaned

    def _is_valid_entity_candidate(self, entity_type: str, value: str) -> bool:
        normalized = value.strip()
        if not normalized:
            return False
        if normalized in self.generic_terms:
            return False
        if len(normalized) < 2:
            return False
        if entity_type in {"教学场景", "语法点"} and len(normalized) < 3:
            return False
        if entity_type == "工具/API":
            if len(normalized) < 2:
                return False
            if not re.search(r"[A-Za-z0-9\u4e00-\u9fff]", normalized):
                return False
            if any(k in normalized for k in self.tool_forbidden_phrases):
                return False
        # Drop heavy boilerplate snippets.
        if re.search(r"^(例如|比如|建议|结论|说明|注意事项)[：:]?$", normalized):
            return False
        if self._looks_like_noisy_text(normalized):
            return False
        return True

    def _is_valid_relation_candidate(
        self,
        relation_type: str,
        source_type: str,
        target_type: str,
        source_name: str,
        target_name: str,
    ) -> bool:
        if source_name.strip() == target_name.strip():
            return False
        if self._is_noisy_relation_target(relation_type, target_name):
            return False
        allowed_pairs = {
            "适用课程": {("知识点", "课程章节"), ("知识点", "教学场景")},
            "前置依赖": {("知识点", "知识点")},
            "包含": {("知识点", "语法点"), ("知识点", "知识点")},
            "关联工具": {("知识点", "工具/API")},
            "常见误用": {("知识点", "知识点"), ("知识点", "报错类型")},
            "导致": {("知识点", "报错类型")},
        }
        if relation_type in allowed_pairs:
            return (source_type, target_type) in allowed_pairs[relation_type]
        return True

    def _is_noisy_relation_target(self, relation_type: str, value: str) -> bool:
        text = (value or "").strip()
        if not text:
            return True
        compact = re.sub(r"\s+", "", text)
        if len(compact) < 2:
            return True
        if relation_type == "前置依赖":
            if self._looks_like_sentence_or_code(text):
                return True
            if len(text) > 12:
                return True
            if any(phrase in text for phrase in self.prerequisite_forbidden_phrases):
                return True
            if re.search(r"[，,。！？!?；;:：]{2,}", text):
                return True
        elif relation_type == "常见误用":
            if self._looks_like_sentence_or_code(text):
                return True
            if text in self.generic_terms or text.startswith(self.noisy_prefixes):
                return True
            if len(text) > 16:
                return True
            if re.fullmatch(r"(null|none|n/a|todo|暂无)", text.lower()):
                return True
            if re.search(r"[。！？!?；;]{1,}", text):
                return True
        elif relation_type == "关联工具":
            if self._looks_like_sentence_or_code(text):
                return True
            if any(k in text for k in self.tool_forbidden_phrases):
                return True
            if not self._looks_like_tool_or_api(text):
                return True
        elif relation_type == "导致":
            if self._looks_like_sentence_or_code(text):
                return True
            if any(k in text for k in ("课程", "章节", "模块", "场景")):
                return True
        return False

    @staticmethod
    def _looks_like_sentence_or_code(text: str) -> bool:
        if len(text) > 28:
            return True
        if re.search(r"[。！？!?；;]", text):
            return True
        if re.search(r"(def |class |print\(|return |for |while |\{|\}|=>|==|!=)", text):
            return True
        return False

    @staticmethod
    def _looks_like_tool_or_api(text: str) -> bool:
        tool_tokens = (
            "api",
            "sdk",
            "ide",
            "python",
            "pip",
            "conda",
            "numpy",
            "pandas",
            "matplotlib",
            "seaborn",
            "requests",
            "json",
            "os",
            "sys",
            "pathlib",
            "open",
            "append",
            "read",
            "write",
            "len",
            "range",
            "enumerate",
            "zip",
            "dict",
            "list",
            "set",
            "neo4j",
            "cypher",
            "fastapi",
        )
        lowered = text.lower()
        if any(k in text for k in ("课程", "章节", "模块", "主题", "教学", "基础", "进阶", "入门")):
            return False
        if any(tok in lowered for tok in tool_tokens):
            return True
        if bool(re.search(r"[A-Za-z_][A-Za-z0-9_]{1,}", text)):
            return True
        # Common concise API/function style in Chinese context.
        if any(text.endswith(suffix) for suffix in ("函数", "方法", "接口", "库")) and len(text) <= 12:
            return True
        return False

    def _looks_like_noisy_text(self, value: str) -> bool:
        text = value.strip()
        if not text:
            return True
        if text.startswith(self.noisy_prefixes):
            return True
        if re.search(r"[\[\]{}<>`]", text):
            return True
        if self._looks_like_sentence_or_code(text):
            return True
        return False

    def _entity(self, doc: SourceDocument, entity_type: str, name: str) -> EntityRef:
        canonical = self.alias_service.normalize_entity(entity_type, name)
        return EntityRef(
            entity_type=entity_type,
            name=canonical,
            source_doc_id=doc.doc_id,
            source_type=doc.source_type,
            course_module=doc.course_module,
            chapter_name=doc.chapter_name,
        )

    def _relation(
        self,
        doc: SourceDocument,
        relation_type: str,
        source_name: str,
        source_type: str,
        target_name: str,
        target_type: str,
    ) -> RelationRef:
        return RelationRef(
            relation_type=relation_type,
            source_name=self.alias_service.normalize_entity(source_type, source_name),
            source_type=source_type,
            target_name=self.alias_service.normalize_entity(target_type, target_name),
            target_type=target_type,
            source_doc_id=doc.doc_id,
            doc_source_type=doc.source_type,
            course_module=doc.course_module,
            chapter_name=doc.chapter_name,
        )

    def _post_process(self, result: ExtractionResult) -> ExtractionResult:
        corrected_relations: list[RelationRef] = []
        for rel in result.relations:
            corrected_relations.append(self._correct_relation_direction(rel))

        entity_seen: set[tuple[str, str]] = set()
        dedup_entities: list[EntityRef] = []
        for entity in result.entities:
            key = (entity.entity_type, entity.name)
            if key in entity_seen:
                continue
            entity_seen.add(key)
            dedup_entities.append(entity)

        rel_seen: set[tuple[str, str, str, str, str]] = set()
        dedup_relations: list[RelationRef] = []
        for rel in corrected_relations:
            key = (rel.relation_type, rel.source_type, rel.source_name, rel.target_type, rel.target_name)
            if key in rel_seen:
                continue
            rel_seen.add(key)
            dedup_relations.append(rel)

        return result.model_copy(update={"entities": dedup_entities, "relations": dedup_relations})

    def _correct_relation_direction(self, relation: RelationRef) -> RelationRef:
        if relation.relation_type == "对应解决方案" and relation.source_type == "解决方案":
            return relation.model_copy(
                update={
                    "source_name": relation.target_name,
                    "source_type": relation.target_type,
                    "target_name": relation.source_name,
                    "target_type": relation.source_type,
                }
            )
        return relation

    @staticmethod
    def _root_entity_type(source_type: str) -> str:
        if source_type == "error_note":
            return "报错类型"
        if source_type == "faq_entry":
            return "教学场景"
        return "知识点"
