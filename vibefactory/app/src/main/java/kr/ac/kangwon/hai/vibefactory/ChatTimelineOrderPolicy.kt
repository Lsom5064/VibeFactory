package kr.ac.kangwon.hai.vibefactory

/** Restores server chronology while retaining local bubble IDs, edits and attachments. */
internal object ChatTimelineOrderPolicy {
    private val timestampFormatter = KoreanTimestampFormatter()
    private val eventIdPattern = Regex("^[0-9a-fA-F]{32}$")

    fun eventId(message: ChatMessage): String? {
        message.serverEventId?.takeIf { it.isNotBlank() }?.let { return it }
        if (!message.id.startsWith("timeline-") && !message.id.startsWith("artifact-")) return null
        return message.id.substringAfterLast('-').takeIf { it.matches(eventIdPattern) }
    }

    fun reconcile(
        timeline: MutableList<ChatMessage>,
        serverMessages: List<ChatMessage>,
        submittedPrompt: String? = null
    ): Boolean {
        var changed = false
        val matchedIndices = mutableSetOf<Int>()
        val lastReviewEvent = serverMessages.lastOrNull(PromptReviewMessagePolicy::isPromptReview)
        for (server in serverMessages) {
            val serverId = eventId(server) ?: continue
            val identified = timeline.indices.filter { eventId(timeline[it]) == serverId }
            val matches = identified.ifEmpty {
                val candidates = timeline.indices.filter { index ->
                    val local = timeline[index]
                    index !in matchedIndices && eventId(local) == null &&
                        sameEventContent(local, server)
                }
                val candidate = candidates.minByOrNull { index -> timeDistance(timeline[index], server) }
                    ?: timeline.indices.lastOrNull { index ->
                        val local = timeline[index]
                        server === lastReviewEvent && index !in matchedIndices && eventId(local) == null &&
                            PromptReviewMessagePolicy.isPromptReview(local) &&
                            !submittedPrompt.isNullOrBlank() &&
                            normalize(local.promptReviewText ?: local.body) == normalize(submittedPrompt)
                    }
                listOfNotNull(candidate)
            }
            for (index in matches) {
                matchedIndices += index
                val local = timeline[index]
                // User bubbles retain the original send time; their ordering uses serverCreatedAt.
                // A reviewed prompt retains its edited text, rather than reverting to the draft.
                val updated = local.copy(
                    createdAt = if (local.kind == MessageKind.USER) local.createdAt ?: server.createdAt
                        else server.createdAt ?: local.createdAt,
                    serverEventId = serverId,
                    serverEventSequence = server.serverEventSequence ?: local.serverEventSequence,
                    serverCreatedAt = server.serverCreatedAt ?: server.createdAt ?: local.serverCreatedAt,
                    eventType = server.eventType ?: local.eventType
                )
                if (updated != local) {
                    timeline[index] = updated
                    changed = true
                }
            }
        }
        return changed
    }

    fun chronological(messages: List<ChatMessage>): List<ChatMessage> = messages
        .mapIndexed { index, message -> index to message }
        .sortedWith(
            compareBy<Pair<Int, ChatMessage>> { (_, message) -> timestamp(message) ?: Long.MAX_VALUE }
                .thenBy { (_, message) -> message.serverEventSequence ?: Long.MAX_VALUE }
                .thenBy { (index, _) -> index }
        )
        .map { (_, message) -> message }

    private fun sameEventContent(local: ChatMessage, server: ChatMessage): Boolean {
        if (local.isLoading || local.kind != server.kind) return false
        if (local.eventType != null && server.eventType != null && local.eventType != server.eventType) return false
        if (PromptReviewMessagePolicy.areEquivalent(local, server)) return true
        val body = normalize(local.body)
        if (body != normalize(server.body)) return false
        if (body.isBlank()) {
            return local.kind == MessageKind.USER && local.allImagePreviews().isNotEmpty() &&
                AttachmentOnlyMessagePolicy.imageSelectionsEquivalent(local.allImagePreviews(), server.allImagePreviews())
        }
        return true
    }

    private fun timestamp(message: ChatMessage): Long? = timestampFormatter
        .parseDate(message.serverCreatedAt ?: message.createdAt)?.time

    private fun timeDistance(local: ChatMessage, server: ChatMessage): Long {
        val first = timestamp(local) ?: return Long.MAX_VALUE
        val second = timestamp(server) ?: return Long.MAX_VALUE
        return kotlin.math.abs(first - second)
    }

    private fun normalize(value: String?): String = value.orEmpty().trim()
        .replace(Regex("\\s+"), " ")
}
