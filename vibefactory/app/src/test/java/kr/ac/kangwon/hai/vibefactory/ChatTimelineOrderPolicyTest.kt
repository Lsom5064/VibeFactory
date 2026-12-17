package kr.ac.kangwon.hai.vibefactory

import org.junit.Assert.*
import org.junit.Test

class ChatTimelineOrderPolicyTest {
    private fun message(id: String, kind: MessageKind, text: String, time: String) = ChatMessage(
        id = id, kind = kind, title = null, body = text, createdAt = time,
        eventType = if (kind == MessageKind.USER) "user_message" else "assistant_message"
    )

    private fun canonical(sequence: Long, kind: MessageKind, text: String, time: String) =
        message("timeline-task-${sequence.toString().padStart(32, '0')}", kind, text, time).copy(
            serverEventId = sequence.toString().padStart(32, '0'),
            serverEventSequence = sequence, serverCreatedAt = time
        )

    @Test
    fun editedPromptReturnsBeforeSubmissionWithoutLosingFinalTextOrLocalSendTime() {
        val request = message("local-request", MessageKind.USER, "앱 요청", "2026-10-13 15:37:31")
        val submit = message("prompt-review-submit-task", MessageKind.USER, "전송했어요", "2026-10-13 15:38:34")
        val review = message("legacy-confirmation", MessageKind.CONFIRMATION, "사용자가 편집한 최종 명세", "2026-10-13 15:38:35")
            .copy(confirmAction = "submit_initial_prompt", promptReviewText = "사용자가 편집한 최종 명세")
        val cached = mutableListOf(request, submit, review)
        val source = listOf(
            canonical(10, MessageKind.USER, "앱 요청", "2026-10-13T06:38:05Z"),
            canonical(11, MessageKind.CONFIRMATION, "처음 제시한 명세", "2026-10-13T06:38:05Z")
                .copy(confirmAction = "submit_initial_prompt", promptReviewText = "처음 제시한 명세"),
            canonical(12, MessageKind.USER, "전송했어요", "2026-10-13T06:38:35Z")
        )

        assertTrue(ChatTimelineOrderPolicy.reconcile(cached, source, "사용자가 편집한 최종 명세"))
        assertEquals(listOf(request.id, review.id, submit.id), ChatTimelineOrderPolicy.chronological(cached).map { it.id })
        assertEquals(request.createdAt, cached[0].createdAt)
        assertEquals(review.body, cached[2].body)
        assertEquals("2026-10-13T06:38:05Z", cached[2].createdAt)
        assertFalse(ChatTimelineOrderPolicy.reconcile(cached, source, "사용자가 편집한 최종 명세"))
    }

    @Test
    fun sameSecondUsesServerSequenceRatherThanReceiptOrderOrRandomId() {
        val time = "2026-10-13T06:38:05Z"
        val request = canonical(1, MessageKind.USER, "앱 요청", time)
        val response = canonical(2, MessageKind.ASSISTANT, "응답", time)
        val nextRequest = canonical(3, MessageKind.USER, "추가 요청", time)
        assertEquals(listOf(request, response, nextRequest),
            ChatTimelineOrderPolicy.chronological(listOf(nextRequest, response, request)))
    }

    @Test
    fun repeatedIdenticalRequestsBindToTheirOwnEvents() {
        val first = message("local-first", MessageKind.USER, "다시 해줘", "2026-10-13 15:38:00")
        val second = message("local-second", MessageKind.USER, "다시 해줘", "2026-10-13 15:40:00")
        val cache = mutableListOf(first, second)
        ChatTimelineOrderPolicy.reconcile(cache, listOf(
            canonical(1, MessageKind.USER, "다시 해줘", "2026-10-13T06:38:00Z"),
            canonical(2, MessageKind.USER, "다시 해줘", "2026-10-13T06:40:00Z")
        ))
        assertEquals(listOf(1L, 2L), cache.map { it.serverEventSequence })
        assertEquals(listOf(first.id, second.id), cache.map { it.id })
    }

    @Test
    fun canonicalIdentityWinsWhenContentWasLocallyEdited() {
        val server = canonical(5, MessageKind.ASSISTANT, "원문", "2026-10-13T06:38:00Z")
        val cache = mutableListOf(server.copy(body = "로컬 표시", serverEventSequence = null,
            serverCreatedAt = null, createdAt = "2026-10-14 10:00:00"))
        ChatTimelineOrderPolicy.reconcile(cache, listOf(server))
        assertEquals("로컬 표시", cache.single().body)
        assertEquals(server.createdAt, cache.single().createdAt)
        assertEquals(5L, cache.single().serverEventSequence)
    }

    @Test
    fun legacyImageOnlyBubbleKeepsOriginalAttachmentWhileAcquiringChronology() {
        val local = message("local-image", MessageKind.USER, "", "2026-10-13 15:38:00")
            .copy(imagePreviews = listOf(ChatImagePreview("sketch.png", "original-image")))
        val server = canonical(2, MessageKind.USER, "", "2026-10-13T06:38:01Z")
            .copy(imagePreviews = listOf(ChatImagePreview("sketch.png", remoteUrl = "https://example.test/image")))
        val cache = mutableListOf(local)
        ChatTimelineOrderPolicy.reconcile(cache, listOf(server))
        assertEquals(local.imagePreviews, cache.single().imagePreviews)
        assertEquals(server.serverEventId, cache.single().serverEventId)
    }

    @Test
    fun unsentLocalInputAndLegacyServerRemainVisible() {
        val server = message("old-server", MessageKind.ASSISTANT, "답변", "2026-10-13T06:38:00Z")
        val local = message("local-pending", MessageKind.USER, "아직 전송 중", "2026-10-13 15:39:00")
        assertEquals(listOf(server, local), ChatTimelineOrderPolicy.chronological(listOf(local, server)))
    }
}
