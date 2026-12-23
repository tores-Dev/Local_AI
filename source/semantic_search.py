"""현재 방의 문답을 검색어와 의미가 가까운 순으로 정렬합니다."""
from time import perf_counter

from .embedding_cache import EmbeddingCache
from .embedding_client import embed, select_embedding_model


def split_text(text):
    """긴 문답은 400자씩 나누고 경계에서 50자를 겹칩니다."""
    for start in range(0, len(text), 350):
        yield text[start:start + 400]
        if start + 400 >= len(text):
            break


def cosine_similarity(query_vector, text_vector):
    # embed()에서 두 벡터의 길이를 1로 맞췄으므로 내적이 코사인 유사도입니다.
    if len(query_vector) != len(text_vector):
        raise ValueError("검색어와 문답의 벡터 차원이 다릅니다.")
    return sum(a * b for a, b in zip(query_vector, text_vector))


def semantic_search(database, query, settings, *, report=None):
    start = perf_counter()
    query = query.strip()
    if not 1 <= len(query) <= 400:
        raise ValueError("사용법: semantic0 검색어 (1~400자)")
    turns = database.room_turns()
    if not turns:
        return []

    port, timeout = settings["server_port"], settings["timeout_seconds"]
    model, model_key = select_embedding_model(port, timeout)
    query_vector = embed(port, timeout, model, "task: search result | query: " + query)

    def compute(text):
        return embed(port, timeout, model, text)

    results = []
    with EmbeddingCache(database, model_key, len(query_vector)) as cache:
        for turn_id, question, answer in turns:
            best_score = None
            for part, fragment in enumerate(split_text(question + "\n" + answer)):
                text = "title: none | text: " + fragment
                text_vector = cache.get_or_create(turn_id, part, text, compute)
                score = cosine_similarity(query_vector, text_vector)
                if best_score is None or score > best_score:
                    best_score, best_fragment = score, fragment
            results.append((best_score, turn_id, question, best_fragment))

    # 문답마다 가장 관련 있는 조각만 남깁니다. 동점이면 최신 문답이 먼저입니다.
    results.sort(key=lambda row: row[0], reverse=True)
    if report is not None:
        if cache.error is not None:
            report(f"[캐시 경고] {cache.error} · 캐시를 사용할 수 없는 조각은 직접 계산했습니다.")
        report(f"[문답 조각] 재사용 {cache.hits}개 | 새로 계산 {cache.misses}개"
               f" | 검색 {perf_counter() - start:.2f}초")
    return results[:3]
