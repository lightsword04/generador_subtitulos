"""Segmentación de subtítulos (clásico y TikTok), anti-solapamiento, snap y offset."""

from __future__ import annotations

from core.models import Project, Segment, Word

SILENCE_GAP_MS = 800


def snap_to_frame(ms: int, fps: float) -> int:
    """Ajusta un tiempo en milisegundos al frame más cercano para el fps dado."""
    if fps <= 0:
        raise ValueError(f"El valor de fps debe ser positivo, recibido: {fps}")
    frame = round(ms * fps / 1000.0)
    return max(0, int(round(frame * 1000.0 / fps)))


def apply_offset_and_snap(
    start_ms: int,
    end_ms: int,
    offset_ms: int,
    fps: float,
) -> tuple[int, int]:
    """Suma offset_ms a los tiempos originales y aplica snap a frames sin mutar origen."""
    raw_start = max(0, start_ms + offset_ms)
    raw_end = max(raw_start, end_ms + offset_ms)
    snapped_start = snap_to_frame(raw_start, fps)
    snapped_end = max(snapped_start, snap_to_frame(raw_end, fps))
    return snapped_start, snapped_end


def prevent_overlaps(segments: list[Segment]) -> list[Segment]:
    """Garantiza que ningún segmento se solape con el siguiente (end_ms <= next.start_ms)."""
    if not segments:
        return []

    ordered = sorted(segments, key=lambda s: (s.start_ms, s.end_ms))
    result: list[Segment] = [seg.model_copy(deep=True) for seg in ordered]

    for idx in range(len(result) - 1):
        curr = result[idx]
        nxt = result[idx + 1]
        if curr.end_ms > nxt.start_ms:
            curr.end_ms = max(curr.start_ms, nxt.start_ms)
        if nxt.start_ms < curr.end_ms:
            nxt.start_ms = curr.end_ms
            nxt.end_ms = max(nxt.start_ms, nxt.end_ms)

    for idx, seg in enumerate(result, start=1):
        seg.id = idx

    return result


def _words_from_segments(segments: list[Segment]) -> list[tuple[Word, Segment]]:
    """Extrae palabras con su segmento de origen; si faltan words, las estima del texto."""
    items: list[tuple[Word, Segment]] = []
    for seg in segments:
        if seg.words:
            for w in seg.words:
                if w.text.strip():
                    items.append((w.model_copy(deep=True), seg))
            continue

        tokens = [t for t in seg.text.strip().split() if t]
        if not tokens:
            continue
        duracion = max(1, seg.end_ms - seg.start_ms)
        paso = duracion / len(tokens)
        for i, tok in enumerate(tokens):
            w_start = seg.start_ms + int(round(i * paso))
            w_end = seg.start_ms + int(round((i + 1) * paso))
            items.append((Word(text=tok, start_ms=w_start, end_ms=max(w_start, w_end)), seg))
    return items


def _wrap_lines(words: list[Word], max_chars_per_line: int, max_lines: int) -> str | None:
    """Intenta acomodar palabras en hasta max_lines líneas; devuelve None si no cabe."""
    lines: list[str] = []
    current = ""

    for w in words:
        token = w.text.strip()
        if not token:
            continue
        candidate = token if not current else f"{current} {token}"
        if len(candidate) <= max_chars_per_line:
            current = candidate
        else:
            if current:
                lines.append(current)
                current = token
            else:
                lines.append(token[:max_chars_per_line])
                current = ""
            if len(lines) >= max_lines:
                return None

    if current:
        lines.append(current)
    if len(lines) > max_lines:
        return None
    return "\n".join(lines)


def segment_classic(
    segments: list[Segment],
    max_chars_per_line: int = 42,
    max_lines: int = 2,
    min_duration_ms: int = 1000,
    max_duration_ms: int = 6000,
) -> list[Segment]:
    """Re-segmenta en modo clásico (máx. 2 líneas x 42 chars, 1000-6000 ms, sin solapes)."""
    word_entries = _words_from_segments(segments)
    if not word_entries:
        return []

    buckets: list[tuple[list[Word], Segment]] = []
    curr_words: list[Word] = []
    curr_template = word_entries[0][1]

    for word, template_seg in word_entries:
        if not curr_words:
            curr_words = [word]
            curr_template = template_seg
            continue

        gap = word.start_ms - curr_words[-1].end_ms
        projected_dur = word.end_ms - curr_words[0].start_ms
        wrapped = _wrap_lines([*curr_words, word], max_chars_per_line, max_lines)

        if gap <= SILENCE_GAP_MS and projected_dur <= max_duration_ms and wrapped is not None:
            curr_words.append(word)
        else:
            buckets.append((curr_words, curr_template))
            curr_words = [word]
            curr_template = template_seg

    if curr_words:
        buckets.append((curr_words, curr_template))

    built: list[Segment] = []
    for idx, (words_group, template_seg) in enumerate(buckets, start=1):
        start_ms = words_group[0].start_ms
        end_ms = max(start_ms, words_group[-1].end_ms)
        if end_ms - start_ms < min_duration_ms:
            end_ms = start_ms + min_duration_ms
        if end_ms - start_ms > max_duration_ms:
            end_ms = start_ms + max_duration_ms

        texto = _wrap_lines(words_group, max_chars_per_line, max_lines)
        if texto is None:
            texto = " ".join(w.text.strip() for w in words_group)

        built.append(
            Segment(
                id=idx,
                start_ms=start_ms,
                end_ms=end_ms,
                text=texto,
                words=words_group,
                style_id=template_seg.style_id,
                effect_in=template_seg.effect_in.model_copy(deep=True),
                effect_out=template_seg.effect_out.model_copy(deep=True),
            )
        )

    return prevent_overlaps(built)


def segment_tiktok(
    segments: list[Segment],
    words_per_screen: int = 3,
) -> list[Segment]:
    """Re-segmenta en modo TikTok agrupando de 1 a words_per_screen palabras por pantalla."""
    if words_per_screen < 1:
        raise ValueError("words_per_screen debe ser al menos 1.")

    word_entries = _words_from_segments(segments)
    if not word_entries:
        return []

    built: list[Segment] = []
    chunk: list[Word] = []
    chunk_template = word_entries[0][1]

    for word, template_seg in word_entries:
        if not chunk:
            chunk = [word]
            chunk_template = template_seg
            continue

        gap = word.start_ms - chunk[-1].end_ms
        if len(chunk) < words_per_screen and gap <= SILENCE_GAP_MS:
            chunk.append(word)
        else:
            built.append(
                Segment(
                    id=len(built) + 1,
                    start_ms=chunk[0].start_ms,
                    end_ms=max(chunk[0].start_ms, chunk[-1].end_ms),
                    text=" ".join(w.text.strip() for w in chunk),
                    words=chunk,
                    style_id=chunk_template.style_id,
                    effect_in=chunk_template.effect_in.model_copy(deep=True),
                    effect_out=chunk_template.effect_out.model_copy(deep=True),
                )
            )
            chunk = [word]
            chunk_template = template_seg

    if chunk:
        built.append(
            Segment(
                id=len(built) + 1,
                start_ms=chunk[0].start_ms,
                end_ms=max(chunk[0].start_ms, chunk[-1].end_ms),
                text=" ".join(w.text.strip() for w in chunk),
                words=chunk,
                style_id=chunk_template.style_id,
                effect_in=chunk_template.effect_in.model_copy(deep=True),
                effect_out=chunk_template.effect_out.model_copy(deep=True),
            )
        )

    return prevent_overlaps(built)


def segment_by_max_chars(
    segments: list[Segment],
    max_chars: int = 24,
    max_lines: int = 1,
    max_words: int | None = None,
) -> list[Segment]:
    """Segmenta palabras respetando exactamente el largo máximo de letras, líneas y palabras."""
    if max_chars < 1:
        raise ValueError("max_chars debe ser al menos 1.")
    if max_lines < 1:
        raise ValueError("max_lines debe ser al menos 1.")
    if max_words is not None and max_words < 1:
        raise ValueError("max_words debe ser al menos 1 o None.")

    word_entries = _words_from_segments(segments)
    if not word_entries:
        return []

    buckets: list[tuple[list[Word], Segment]] = []
    curr_words: list[Word] = []
    curr_template = word_entries[0][1]

    for word, template_seg in word_entries:
        if not curr_words:
            curr_words = [word]
            curr_template = template_seg
            continue

        gap = word.start_ms - curr_words[-1].end_ms
        under_word_limit = max_words is None or len(curr_words) < max_words
        wrapped = _wrap_lines([*curr_words, word], max_chars, max_lines)

        if gap <= SILENCE_GAP_MS and under_word_limit and wrapped is not None:
            curr_words.append(word)
        else:
            buckets.append((curr_words, curr_template))
            curr_words = [word]
            curr_template = template_seg

    if curr_words:
        buckets.append((curr_words, curr_template))

    built: list[Segment] = []
    for idx, (words_group, template_seg) in enumerate(buckets, start=1):
        start_ms = words_group[0].start_ms
        end_ms = max(start_ms, words_group[-1].end_ms)
        texto = _wrap_lines(words_group, max_chars, max_lines)
        if texto is None:
            texto = " ".join(w.text.strip() for w in words_group)

        built.append(
            Segment(
                id=idx,
                start_ms=start_ms,
                end_ms=end_ms,
                text=texto,
                words=words_group,
                style_id=template_seg.style_id,
                effect_in=template_seg.effect_in.model_copy(deep=True),
                effect_out=template_seg.effect_out.model_copy(deep=True),
            )
        )

    return prevent_overlaps(built)


def prepare_segments_for_export(project: Project) -> list[Segment]:
    """Prepara una copia de los segmentos con offset_ms y snap a frames aplicados."""
    prepared: list[Segment] = []
    for seg in project.segments:
        nuevo = seg.model_copy(deep=True)
        nuevo.start_ms, nuevo.end_ms = apply_offset_and_snap(
            seg.start_ms,
            seg.end_ms,
            project.offset_ms,
            project.fps,
        )
        for word in nuevo.words:
            word.start_ms, word.end_ms = apply_offset_and_snap(
                word.start_ms,
                word.end_ms,
                project.offset_ms,
                project.fps,
            )
        prepared.append(nuevo)
    return prevent_overlaps(prepared)
