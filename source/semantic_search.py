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
    score = sum(a * b for a, b in zip(query_vector, text_vector))
    # 부동소수점 오차로 범위를 아주 조금 벗어나는 경우를 보정합니다.
    return max(-1.0, min(1.0, score))


def semantic_search(database, query, settings, *, report=None, skip_recent=0, full_answer=False):
    start = perf_counter()
    query = query.strip()
    if not 1 <= len(query) <= 400:
        raise ValueError("사용법: semantic0 검색어 (1~400자)")
    # room_turns()는 최신순입니다. 수동 검색은 처음부터 전부 확인합니다.
    turns = database.room_turns()[skip_recent:]
    if not turns:
        if report is not None:
            report("이 방에 저장된 대화가 없습니다.")
        return []

    port, timeout = settings["server_port"], settings["timeout_seconds"]
    model, model_key = select_embedding_model(port, timeout)
    query_vector = embed(port, timeout, model, "task: search result | query: " + query)

    def compute(text):
        return embed(port, timeout, model, text)

    minimum_score = settings["semantic_min_score"]
    highest_score = None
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

            # 기준에 못 미친 문답은 본문을 돌려주지 않고 최고점만 집계합니다.
            if highest_score is None or best_score > highest_score:
                highest_score = best_score
            if best_score >= minimum_score:
                # 화면에는 원본 답변을, 토큰 한도가 있는 RAG에는 일치한 조각을 보냅니다.
                results.append((best_score, turn_id, question, answer if full_answer else best_fragment))

    # 문답마다 가장 관련 있는 조각만 남깁니다. 동점이면 최신 문답이 먼저입니다.
    results.sort(key=lambda row: row[0], reverse=True)
    if report is not None:
        if cache.error is not None:
            report(f"[캐시 경고] {cache.error} · 캐시를 사용할 수 없는 조각은 직접 계산했습니다.")
        report(f"[유사도] 기준 {minimum_score:g} 이상 | 최고 {highest_score:.3f}"
               f" | 통과 {len(results)}/{len(turns)}쌍")
        report(f"[문답 조각] 재사용 {cache.hits}개 | 새로 계산 {cache.misses}개"
               f" | 검색 {perf_counter() - start:.2f}초")
        if not results:
            report("기준을 충족하는 대화가 없습니다.")
    return results[:3]
