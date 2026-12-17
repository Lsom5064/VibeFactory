package kr.ac.kangwon.hai.vibefactory

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.text.TextUtils
import android.view.ActionMode
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.core.content.ContextCompat
import androidx.recyclerview.widget.DiffUtil
import androidx.recyclerview.widget.ListAdapter
import androidx.recyclerview.widget.RecyclerView

class TaskSummaryAdapter(
    private val onClick: (TaskSummary) -> Unit,
    private val onDelete: (TaskSummary) -> Unit
) : ListAdapter<TaskSummaryAdapter.TaskRow, TaskSummaryAdapter.TaskViewHolder>(TaskRowDiffCallback) {

    data class TaskRow(
        val task: TaskSummary,
        val selected: Boolean
    )

    companion object {
        private val TaskRowDiffCallback = object : DiffUtil.ItemCallback<TaskRow>() {
            override fun areItemsTheSame(oldItem: TaskRow, newItem: TaskRow): Boolean {
                return oldItem.task.taskId == newItem.task.taskId
            }

            override fun areContentsTheSame(oldItem: TaskRow, newItem: TaskRow): Boolean {
                return oldItem == newItem
            }
        }
    }

    fun submitList(newItems: List<TaskSummary>, selectedTaskId: String?) {
        submitList(newItems.map { task -> TaskRow(task, task.taskId == selectedTaskId) })
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): TaskViewHolder {
        val view = LayoutInflater.from(parent.context).inflate(R.layout.item_task_summary, parent, false)
        return TaskViewHolder(view)
    }

    override fun onBindViewHolder(holder: TaskViewHolder, position: Int) {
        val row = getItem(position)
        holder.bind(row.task, row.selected)
    }

    class TaskViewHolder(
        view: View,
    ) : RecyclerView.ViewHolder(view) {
        private val runtimeBadge: TextView = view.findViewById(R.id.taskRuntimeBadge)
        private val title: TextView = view.findViewById(R.id.taskTitle)
        private val subtitle: TextView = view.findViewById(R.id.taskSubtitle)
        private val status: TextView = view.findViewById(R.id.taskStatus)
        private val btnHideTask: ImageButton = view.findViewById(R.id.btnHideTask)

        fun bind(item: TaskSummary, selected: Boolean) {
            val context = itemView.context
            runtimeBadge.visibility = if (item.hasRuntimeError) View.VISIBLE else View.GONE
            title.text = item.title
            subtitle.text = listOfNotNull(item.subtitle, item.updatedAt).joinToString(" • ")
            status.text = if (item.hasRuntimeError) {
                context.getString(R.string.task_runtime_error_status)
            } else if (item.hasApk) {
                context.getString(R.string.task_status_with_apk, item.status)
            } else {
                item.status
            }

            itemView.setBackgroundColor(
                when {
                    selected && item.hasRuntimeError -> ContextCompat.getColor(context, R.color.task_runtime_error_bg_selected)
                    selected -> ContextCompat.getColor(context, R.color.drawer_history_item_selected)
                    item.hasRuntimeError -> ContextCompat.getColor(context, R.color.task_runtime_error_bg)
                    else -> ContextCompat.getColor(context, android.R.color.transparent)
                }
            )
            val rowClickListener = View.OnClickListener { onClick(item) }
            itemView.setOnClickListener(rowClickListener)
            runtimeBadge.setOnClickListener(rowClickListener)
            title.setOnClickListener(rowClickListener)
            subtitle.setOnClickListener(rowClickListener)
            status.setOnClickListener(rowClickListener)
            btnHideTask.setOnClickListener { onDelete(item) }
        }

        private val onClick: (TaskSummary) -> Unit
            get() = (bindingAdapter as TaskSummaryAdapter).onClick

        private val onDelete: (TaskSummary) -> Unit
            get() = (bindingAdapter as TaskSummaryAdapter).onDelete
    }
}

class ChatMessageAdapter(
    private val messageSelectionActionModeCallback: ActionMode.Callback,
    private val formatMessageTimestamp: (String?) -> String?,
    private val isConfirmationHandled: (String) -> Boolean,
    private val onConfirmationAccept: (ChatMessage) -> Unit,
    private val onConfirmationDismiss: (ChatMessage) -> Unit,
    private val onPromptReviewOpen: (ChatMessage) -> Unit,
    private val onArtifactDownload: (ChatMessage) -> Unit,
    private val onArtifactInstall: (ChatMessage) -> Unit,
    private val onBuildCancel: (ChatMessage) -> Unit
) : ListAdapter<ChatMessage, ChatMessageAdapter.ChatViewHolder>(ChatMessageDiffCallback) {
    companion object {
        private const val CHAT_MESSAGE_COLLAPSE_CHAR_THRESHOLD = 420
        private const val CHAT_MESSAGE_COLLAPSED_MAX_LINES = 14
        private const val CHAT_MESSAGE_INLINE_RENDER_CHAR_LIMIT = 1_200
        private const val CHAT_MESSAGE_INLINE_DETAIL_CHAR_LIMIT = 1_500
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): ChatViewHolder {
        val view = LayoutInflater.from(parent.context).inflate(R.layout.item_chat_message, parent, false)
        return ChatViewHolder(view)
    }

    override fun onBindViewHolder(holder: ChatViewHolder, position: Int) {
        holder.bind(getItem(position))
    }

    fun refreshConfirmationActions(messageIds: Set<String>) {
        if (messageIds.isEmpty()) return
        currentList.forEachIndexed { index, message ->
            if (message.id in messageIds) {
                notifyItemChanged(index)
            }
        }
    }

    inner class ChatViewHolder(view: View) : RecyclerView.ViewHolder(view) {
        private val dateSeparator: TextView = view.findViewById(R.id.messageDateSeparator)
        private val block: LinearLayout = view.findViewById(R.id.messageBlock)
        private val container: LinearLayout = view.findViewById(R.id.messageBubble)
        private val artifactCard: LinearLayout = view.findViewById(R.id.messageArtifactCard)
        private val artifactMeta: TextView = view.findViewById(R.id.messageArtifactMeta)
        private val artifactName: TextView = view.findViewById(R.id.messageArtifactName)
        private val artifactAction: TextView = view.findViewById(R.id.messageArtifactAction)
        private val title: TextView = view.findViewById(R.id.messageTitle)
        private val body: TextView = view.findViewById(R.id.messageBody)
        private val loadingRow: LinearLayout = view.findViewById(R.id.messageLoadingRow)
        private val loadingText: TextView = view.findViewById(R.id.messageLoadingText)
        private val btnCancelBuild: TextView = view.findViewById(R.id.btnCancelBuild)
        private val imageLabel: TextView = view.findViewById(R.id.messageImageLabel)
        private val imagePreview: ImageView = view.findViewById(R.id.messageImagePreview)
        private val imagePreviewList: LinearLayout = view.findViewById(R.id.messageImagePreviewList)
        private val expandToggle: TextView = view.findViewById(R.id.messageExpandToggle)
        private val detail: TextView = view.findViewById(R.id.messageDetail)
        private val confirmationActions: LinearLayout = view.findViewById(R.id.messageConfirmationActions)
        private val btnConfirmationAccept: Button = view.findViewById(R.id.btnConfirmationAccept)
        private val btnConfirmationDismiss: Button = view.findViewById(R.id.btnConfirmationDismiss)
        private val timestamp: TextView = view.findViewById(R.id.messageTimestamp)

        fun bind(item: ChatMessage) {
            val context = itemView.context
            if (item.kind == MessageKind.DATE_SEPARATOR) {
                bindDateSeparator(item)
                return
            }
            dateSeparator.visibility = View.GONE
            block.visibility = View.VISIBLE
            val isArtifactCard = item.kind == MessageKind.STATUS && !item.artifactTaskId.isNullOrBlank()
            title.customSelectionActionModeCallback = messageSelectionActionModeCallback
            body.customSelectionActionModeCallback = messageSelectionActionModeCallback
            detail.customSelectionActionModeCallback = messageSelectionActionModeCallback
            bindCopyOnLongClick(title) { item.title.orEmpty() }
            bindCopyOnLongClick(body) { item.body }
            bindCopyOnLongClick(detail) { item.detail.orEmpty() }
            title.text = ""
            title.visibility = View.GONE
            bindLoadingState(item, context)
            detail.text = item.detail?.let(::inlineDetailText)
            detail.visibility = if (item.detail.isNullOrBlank()) View.GONE else View.VISIBLE
            val formattedTimestamp = formatMessageTimestamp(item.createdAt)
            timestamp.text = formattedTimestamp
            timestamp.visibility = if (formattedTimestamp.isNullOrBlank()) View.GONE else View.VISIBLE
            bindArtifactCard(item, context)
            bindExpandableChatMessage(item)
            bindImagePreview(item, context)
            bindConfirmationActions(item)
            bindPromptReviewOpen(item)
            bindArtifactActions(item, context)

            val blockParams = block.layoutParams as LinearLayout.LayoutParams
            val bubbleParams = container.layoutParams as LinearLayout.LayoutParams
            when (item.kind) {
                MessageKind.USER -> {
                    container.setPadding(dp(context, 14), dp(context, 12), dp(context, 14), dp(context, 12))
                    blockParams.gravity = Gravity.END
                    blockParams.marginStart = dp(context, 44)
                    blockParams.marginEnd = 0
                    bubbleParams.gravity = Gravity.END
                    bubbleParams.marginStart = 0
                    bubbleParams.marginEnd = 0
                    container.setBackgroundResource(R.drawable.bg_message_user)
                    title.setTextColor(ContextCompat.getColor(context, R.color.user_bubble_meta))
                    body.setTextColor(ContextCompat.getColor(context, R.color.user_bubble_text))
                    imageLabel.setTextColor(ContextCompat.getColor(context, R.color.user_bubble_meta))
                    detail.setTextColor(ContextCompat.getColor(context, R.color.user_bubble_meta))
                    timestamp.setTextColor(ContextCompat.getColor(context, R.color.user_bubble_meta))
                }
                MessageKind.ASSISTANT,
                MessageKind.CONFIRMATION -> {
                    container.setPadding(dp(context, 14), dp(context, 10), dp(context, 14), dp(context, 10))
                    blockParams.gravity = Gravity.START
                    blockParams.marginStart = 0
                    blockParams.marginEnd = dp(context, 44)
                    bubbleParams.gravity = Gravity.START
                    bubbleParams.marginStart = 0
                    bubbleParams.marginEnd = 0
                    container.setBackgroundResource(R.drawable.bg_message_assistant)
                    title.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                    body.setTextColor(ContextCompat.getColor(context, R.color.text_primary))
                    imageLabel.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                    detail.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                    timestamp.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                }
                MessageKind.BUILD_LOG -> {
                    container.setPadding(dp(context, 14), dp(context, 10), dp(context, 14), dp(context, 10))
                    blockParams.gravity = Gravity.START
                    blockParams.marginStart = 0
                    blockParams.marginEnd = dp(context, 56)
                    bubbleParams.gravity = Gravity.START
                    bubbleParams.marginStart = 0
                    bubbleParams.marginEnd = 0
                    container.setBackgroundResource(R.drawable.bg_message_status)
                    title.setTextColor(ContextCompat.getColor(context, R.color.accent_primary_dark))
                    body.setTextColor(ContextCompat.getColor(context, R.color.text_primary))
                    imageLabel.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                    detail.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                    timestamp.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                }
                MessageKind.STATUS -> {
                    container.setPadding(dp(context, 14), dp(context, 10), dp(context, 14), dp(context, 10))
                    blockParams.gravity = Gravity.START
                    blockParams.marginStart = 0
                    blockParams.marginEnd = dp(context, 72)
                    bubbleParams.gravity = Gravity.START
                    bubbleParams.marginStart = 0
                    bubbleParams.marginEnd = 0
                    container.setBackgroundResource(
                        if (isArtifactCard) R.drawable.bg_message_assistant else R.drawable.bg_message_status
                    )
                    title.setTextColor(ContextCompat.getColor(context, R.color.accent_primary_dark))
                    body.setTextColor(ContextCompat.getColor(context, R.color.text_primary))
                    imageLabel.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                    detail.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                    timestamp.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                }
                MessageKind.LOG -> {
                    container.setPadding(dp(context, 14), dp(context, 10), dp(context, 14), dp(context, 10))
                    blockParams.gravity = Gravity.START
                    blockParams.marginStart = 0
                    blockParams.marginEnd = dp(context, 72)
                    bubbleParams.gravity = Gravity.START
                    bubbleParams.marginStart = 0
                    bubbleParams.marginEnd = 0
                    container.setBackgroundResource(R.drawable.bg_message_log)
                    title.setTextColor(ContextCompat.getColor(context, R.color.accent_primary_dark))
                    body.setTextColor(ContextCompat.getColor(context, R.color.text_primary))
                    imageLabel.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                    detail.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                    timestamp.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
                }
                MessageKind.DATE_SEPARATOR -> Unit
            }
            block.layoutParams = blockParams
            container.layoutParams = bubbleParams
        }

        private fun bindDateSeparator(item: ChatMessage) {
            dateSeparator.visibility = View.VISIBLE
            dateSeparator.text = item.body
            dateSeparator.setTextIsSelectable(false)
            dateSeparator.setOnLongClickListener(null)
            block.visibility = View.GONE
        }

        private fun bindLoadingState(item: ChatMessage, context: android.content.Context) {
            if (item.isLoading) {
                body.visibility = View.GONE
                loadingRow.visibility = View.VISIBLE
                loadingText.text = item.body
                if (item.cancelTaskId.isNullOrBlank()) {
                    btnCancelBuild.visibility = View.GONE
                    btnCancelBuild.setOnClickListener(null)
                } else {
                    btnCancelBuild.visibility = View.VISIBLE
                    btnCancelBuild.text = context.getString(R.string.build_cancel)
                    btnCancelBuild.setOnClickListener { onBuildCancel(item) }
                }
            } else {
                loadingRow.visibility = View.GONE
                btnCancelBuild.visibility = View.GONE
                btnCancelBuild.setOnClickListener(null)
                val bodyText = chatMessageBodyText(item, context)
                body.text = bodyText
                body.visibility = if (bodyText.isBlank() && item.allImagePreviews().isNotEmpty()) {
                    View.GONE
                } else {
                    View.VISIBLE
                }
            }
        }

        private fun chatMessageBodyText(item: ChatMessage, context: android.content.Context): CharSequence {
            val inlineBody = inlineBodyText(item)
            return if (item.kind == MessageKind.ASSISTANT || item.kind == MessageKind.CONFIRMATION) {
                ChatMarkdownRenderer.render(context, inlineBody)
            } else {
                inlineBody
            }
        }

        private fun inlineBodyText(item: ChatMessage): String {
            if (!isExpandableChatMessage(item)) return item.body
            if (item.body.length <= CHAT_MESSAGE_INLINE_RENDER_CHAR_LIMIT) return item.body
            return item.body.take(CHAT_MESSAGE_INLINE_RENDER_CHAR_LIMIT).trimEnd() + "\n\n..."
        }

        private fun inlineDetailText(rawDetail: String): String {
            if (rawDetail.length <= CHAT_MESSAGE_INLINE_DETAIL_CHAR_LIMIT) return rawDetail
            return rawDetail.take(CHAT_MESSAGE_INLINE_DETAIL_CHAR_LIMIT).trimEnd() + "\n\n..."
        }

        private fun bindArtifactCard(item: ChatMessage, context: android.content.Context) {
            val isArtifactCard = item.kind == MessageKind.STATUS && !item.artifactTaskId.isNullOrBlank()
            if (!isArtifactCard) {
                artifactCard.visibility = View.GONE
                artifactMeta.text = ""
                artifactName.text = ""
                artifactAction.text = ""
                title.visibility = View.GONE
                body.visibility = if (item.isLoading) View.GONE else View.VISIBLE
                body.maxLines = Int.MAX_VALUE
                body.ellipsize = null
                detail.visibility = if (item.detail.isNullOrBlank()) View.GONE else View.VISIBLE
                return
            }

            artifactCard.visibility = View.VISIBLE
            artifactName.text = artifactDisplayTitle(item)
            artifactMeta.text = artifactDisplayMeta(item, context)
            artifactAction.visibility = View.VISIBLE
            artifactAction.text = when {
                item.artifactDownloading -> item.artifactDownloadProgressPercent
                        ?.let { context.getString(R.string.download_apk_progress, it) }
                    ?: context.getString(R.string.download_apk_waiting_short)
                item.artifactInstalled -> context.getString(R.string.open_generated_app)
                item.artifactCanInstall -> context.getString(R.string.install_apk)
                else -> context.getString(R.string.artifact_download_action)
            }
            imageLabel.visibility = View.GONE
            imagePreview.visibility = View.GONE
            imagePreview.setImageDrawable(null)
            imagePreviewList.visibility = View.GONE
            imagePreviewList.removeAllViews()
            title.visibility = View.GONE
            title.text = ""
            body.visibility = View.GONE
            body.maxLines = 1
            body.ellipsize = TextUtils.TruncateAt.END
            detail.text = if (item.artifactDownloading) item.artifactDownloadProgressText.orEmpty() else ""
            detail.visibility = if (item.artifactDownloading && !item.artifactDownloadProgressText.isNullOrBlank()) {
                View.VISIBLE
            } else View.GONE
            timestamp.setTextColor(ContextCompat.getColor(context, R.color.text_secondary))
        }

        private fun artifactDisplayTitle(item: ChatMessage): String {
            val revision = artifactRevisionLabel(item)
            val rawName = item.body
                .trim()
                .removeSuffix(".apk")
                .removeSuffix(".APK")
                .replace(Regex("""[-\s]+v\d+$""", RegexOption.IGNORE_CASE), "")
                .ifBlank { "APK" }
            return "$rawName $revision"
        }

        private fun artifactDisplayMeta(item: ChatMessage, context: android.content.Context): String {
            val revision = artifactRevisionLabel(item)
            val versionNumber = revision.removePrefix("v").toIntOrNull() ?: 1
            val versionKind = if (versionNumber <= 1) "최초 생성" else "수정본"
            val existingParts = item.detail
                .orEmpty()
                .split("·")
                .map { it.trim() }
                .filter { it.isNotBlank() }
                .filterNot { it.equals("apk", ignoreCase = true) }
                .filterNot { it.matches(Regex("""v\d+""", RegexOption.IGNORE_CASE)) }
                .filterNot { it == "최초 생성" || it == "수정본" }
            return listOf(revision, versionKind, context.getString(R.string.library_file_type_apk))
                .plus(existingParts)
                .joinToString(" · ")
        }

        private fun artifactRevisionLabel(item: ChatMessage): String {
            item.artifactRevisionLabel
                ?.trim()
                ?.takeIf { it.isNotBlank() }
                ?.let { label ->
                    label.removePrefix("build-").toIntOrNull()?.let { return "v$it" }
                    if (label.matches(Regex("""v\d+""", RegexOption.IGNORE_CASE))) return label.lowercase()
                }
            Regex("""(?:^|/)rev_0*(\d+)(?:/|$)""")
                .find(item.artifactApkPath.orEmpty())
                ?.groupValues
                ?.getOrNull(1)
                ?.toIntOrNull()
                ?.let { return "v$it" }
            item.artifactBuildAttempt?.takeIf { it > 0 }?.let { return "v$it" }
            return "v1"
        }

        private fun bindExpandableChatMessage(item: ChatMessage) {
            val isLongChatMessage = isExpandableChatMessage(item)
            body.maxLines = if (isLongChatMessage) CHAT_MESSAGE_COLLAPSED_MAX_LINES else Int.MAX_VALUE
            body.ellipsize = if (isLongChatMessage) TextUtils.TruncateAt.END else null
            if (PromptReviewMessagePolicy.isPromptReview(item)) {
                val canEdit = PromptReviewMessagePolicy.canEdit(item, isConfirmationHandled(item.id))
                val label = itemView.context.getString(when {
                    canEdit -> R.string.prompt_review_open
                    item.promptReviewSubmitted -> R.string.prompt_review_submitted_open
                    else -> R.string.prompt_review_previous_open
                })
                expandToggle.visibility = View.VISIBLE
                expandToggle.text = label
                expandToggle.contentDescription = label
                expandToggle.setOnClickListener {
                    if (PromptReviewMessagePolicy.canEdit(item, isConfirmationHandled(item.id))) {
                        onPromptReviewOpen(item)
                    } else {
                        itemView.context.startActivity(Intent(itemView.context, FullMessageActivity::class.java)
                            .putExtra(FullMessageActivity.EXTRA_TITLE, itemView.context.getString(
                                if (item.promptReviewSubmitted) R.string.prompt_review_submitted_title else R.string.prompt_review_title))
                            .putExtra(FullMessageActivity.EXTRA_BODY, item.promptReviewText ?: item.body))
                    }
                }
                return
            }
            if (!isLongChatMessage) {
                expandToggle.visibility = View.GONE
                expandToggle.setOnClickListener(null)
                return
            }

            body.maxLines = CHAT_MESSAGE_COLLAPSED_MAX_LINES
            body.ellipsize = TextUtils.TruncateAt.END
            expandToggle.visibility = View.VISIBLE
            expandToggle.text = "전체보기"
            expandToggle.contentDescription = "전체보기"
            expandToggle.setOnClickListener {
                val context = itemView.context
                context.startActivity(
                    Intent(context, FullMessageActivity::class.java)
                        .putExtra(FullMessageActivity.EXTRA_BODY, item.body)
                )
            }
        }

        private fun isExpandableChatMessage(item: ChatMessage): Boolean {
            val supportsExpansion = item.kind == MessageKind.USER ||
                item.kind == MessageKind.ASSISTANT ||
                item.kind == MessageKind.CONFIRMATION
            return supportsExpansion && item.body.length > CHAT_MESSAGE_COLLAPSE_CHAR_THRESHOLD
        }

        private fun bindCopyOnLongClick(view: TextView, textProvider: () -> String) {
            view.setTextIsSelectable(false)
            view.setOnLongClickListener {
                val text = textProvider().trim()
                if (text.isBlank()) return@setOnLongClickListener false
                val clipboard = itemView.context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as ClipboardManager
                clipboard.setPrimaryClip(ClipData.newPlainText("message", text))
                Toast.makeText(itemView.context, R.string.message_copied, Toast.LENGTH_SHORT).show()
                true
            }
        }

        private fun bindImagePreview(item: ChatMessage, context: android.content.Context) {
            val previews = item.allImagePreviews()
            if (previews.isEmpty()) {
                imageLabel.visibility = View.GONE
                imagePreview.visibility = View.GONE
                imagePreview.setImageDrawable(null)
                imagePreview.isClickable = false
                imagePreview.setOnClickListener(null)
                imagePreviewList.visibility = View.GONE
                imagePreviewList.removeAllViews()
                return
            }

            imageLabel.text = if (previews.size == 1) {
                previews.first().displayName
                    .takeIf { it.isNotBlank() }
                    ?.let { context.getString(R.string.reference_image_selected, it) }
                    ?: context.getString(R.string.reference_image_attached_message)
            } else {
                context.getString(R.string.reference_images_selected, previews.size)
            }
            imageLabel.visibility = View.VISIBLE
            if (previews.size == 1) {
                bindSingleImagePreview(previews.first(), context)
            } else {
                imagePreview.visibility = View.GONE
                imagePreview.setImageDrawable(null)
                imagePreview.isClickable = false
                imagePreview.setOnClickListener(null)
                bindImagePreviewGrid(previews, context)
            }
        }

        private fun bindSingleImagePreview(preview: ChatImagePreview, context: android.content.Context) {
            imagePreviewList.visibility = View.GONE
            imagePreviewList.removeAllViews()
            bindInlineImagePreview(
                imageView = imagePreview,
                imageBase64 = preview.base64,
                imageUrl = preview.remoteUrl,
                fallbackVisibility = View.GONE,
                maxDimension = 720
            )
            imagePreview.isClickable = true
            imagePreview.setOnClickListener {
                showAttachedImageDialog(
                    context = context,
                    imageBase64 = preview.base64,
                    imageUrl = preview.remoteUrl,
                    imageName = preview.displayName
                )
            }
        }

        private fun bindImagePreviewGrid(
            previews: List<ChatImagePreview>,
            context: android.content.Context
        ) {
            imagePreviewList.removeAllViews()
            imagePreviewList.visibility = View.VISIBLE
            previews.chunked(2).forEachIndexed { rowIndex, rowPreviews ->
                val row = LinearLayout(context).apply {
                    orientation = LinearLayout.HORIZONTAL
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.WRAP_CONTENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply {
                        if (rowIndex > 0) topMargin = dp(context, 6)
                    }
                }
                rowPreviews.forEachIndexed { columnIndex, preview ->
                    row.addView(createImagePreviewThumbnail(preview, context, columnIndex))
                }
                imagePreviewList.addView(row)
            }
        }

        private fun createImagePreviewThumbnail(
            preview: ChatImagePreview,
            context: android.content.Context,
            columnIndex: Int
        ): ImageView {
            return ImageView(context).apply {
                layoutParams = LinearLayout.LayoutParams(dp(context, 104), dp(context, 104)).apply {
                    if (columnIndex > 0) marginStart = dp(context, 6)
                }
                adjustViewBounds = false
                setBackgroundResource(R.drawable.bg_surface_card)
                contentDescription = context.getString(R.string.reference_image_preview_content_description)
                scaleType = ImageView.ScaleType.CENTER_CROP
                isClickable = true
                bindInlineImagePreview(
                    imageView = this,
                    imageBase64 = preview.base64,
                    imageUrl = preview.remoteUrl,
                    fallbackVisibility = View.GONE,
                    maxDimension = 320
                )
                setOnClickListener {
                    showAttachedImageDialog(
                        context = context,
                        imageBase64 = preview.base64,
                        imageUrl = preview.remoteUrl,
                        imageName = preview.displayName
                    )
                }
            }
        }

        private fun showAttachedImageDialog(
            context: android.content.Context,
            imageBase64: String?,
            imageUrl: String?,
            imageName: String?
        ) {
            val imageView = ImageView(context).apply {
                adjustViewBounds = true
                scaleType = ImageView.ScaleType.FIT_CENTER
                setBackgroundColor(ContextCompat.getColor(context, R.color.bg_app))
                contentDescription = context.getString(R.string.reference_image_preview_content_description)
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                )
            }
            bindInlineImagePreview(
                imageView = imageView,
                imageBase64 = imageBase64,
                imageUrl = imageUrl,
                fallbackVisibility = View.GONE,
                maxDimension = 2048
            )
            val content = ScrollView(context).apply {
                setPadding(dp(context, 16), dp(context, 12), dp(context, 16), dp(context, 12))
                addView(imageView)
            }
            AlertDialog.Builder(context)
                .setTitle(
                    imageName
                        ?.takeIf { it.isNotBlank() }
                        ?: context.getString(R.string.attached_image_dialog_title)
                )
                .setView(content)
                .setPositiveButton(android.R.string.ok, null)
                .show()
        }

        private fun bindConfirmationActions(item: ChatMessage) {
            if (item.kind != MessageKind.CONFIRMATION) {
                confirmationActions.visibility = View.GONE
                btnConfirmationAccept.text = itemView.context.getString(R.string.confirmation_accept)
                btnConfirmationDismiss.text = itemView.context.getString(R.string.confirmation_cancel)
                btnConfirmationDismiss.visibility = View.VISIBLE
                btnConfirmationAccept.setOnClickListener(null)
                btnConfirmationDismiss.setOnClickListener(null)
                return
            }

            val isPromptReview = PromptReviewMessagePolicy.isPromptReview(item)
            val handled = isConfirmationHandled(item.id)
            confirmationActions.visibility = if (
                PromptReviewMessagePolicy.shouldShowConfirmationActions(item)
            ) {
                View.VISIBLE
            } else {
                View.GONE
            }
            btnConfirmationDismiss.visibility = if (isPromptReview) View.GONE else View.VISIBLE
            btnConfirmationAccept.text = itemView.context.getString(
                when {
                    isPromptReview -> R.string.prompt_review_open
                    item.confirmAction == "confirm_prebuild_requirements" -> R.string.prebuild_requirements_confirm
                    item.confirmAction == "recheck_prebuild_requirements" -> R.string.prebuild_requirements_recheck
                    else -> R.string.confirmation_accept
                }
            )
            btnConfirmationDismiss.text = itemView.context.getString(R.string.confirmation_cancel)
            btnConfirmationAccept.isEnabled = !handled
            btnConfirmationDismiss.isEnabled = !handled && !isPromptReview
            btnConfirmationAccept.alpha = if (handled) 0.5f else 1.0f
            btnConfirmationDismiss.alpha = if (handled || isPromptReview) 0.5f else 1.0f
            btnConfirmationAccept.setOnClickListener {
                if (!isConfirmationHandled(item.id)) {
                    if (isPromptReview) {
                        onPromptReviewOpen(item)
                    } else {
                        onConfirmationAccept(item)
                    }
                    bindingAdapterPosition.takeIf { it != RecyclerView.NO_POSITION }?.let(::notifyItemChanged)
                }
            }
            btnConfirmationDismiss.setOnClickListener {
                if (!isPromptReview && !isConfirmationHandled(item.id)) {
                    onConfirmationDismiss(item)
                    bindingAdapterPosition.takeIf { it != RecyclerView.NO_POSITION }?.let(::notifyItemChanged)
                }
            }
        }

        private fun bindPromptReviewOpen(item: ChatMessage) {
            if (!PromptReviewMessagePolicy.canEdit(item, isConfirmationHandled(item.id))) {
                container.setOnLongClickListener(null)
                container.isLongClickable = false
                return
            }
            val openReview = View.OnLongClickListener {
                if (!isConfirmationHandled(item.id)) {
                    onPromptReviewOpen(item)
                }
                true
            }
            container.setOnLongClickListener(openReview)
            container.isLongClickable = true
            body.setOnLongClickListener(openReview)
            body.isLongClickable = true
        }

        private fun bindArtifactActions(item: ChatMessage, context: android.content.Context) {
            val isArtifactCard = item.kind == MessageKind.STATUS && !item.artifactTaskId.isNullOrBlank()
            if (!isArtifactCard) {
                artifactCard.setOnClickListener(null)
                artifactAction.setOnClickListener(null)
                artifactCard.isClickable = false
                artifactAction.isClickable = false
                artifactCard.isEnabled = true
                artifactAction.isEnabled = true
                artifactCard.alpha = 1.0f
                artifactAction.alpha = 1.0f
                return
            }

            if (item.artifactDownloading) {
                artifactCard.setOnClickListener(null)
                artifactAction.setOnClickListener(null)
                artifactCard.isClickable = false
                artifactAction.isClickable = false
                artifactCard.isEnabled = false
                artifactAction.isEnabled = false
                artifactCard.alpha = 0.72f
                artifactAction.alpha = 1.0f
                return
            }

            val clickListener = View.OnClickListener {
                if (item.artifactCanInstall || item.artifactInstalled) {
                    onArtifactInstall(item)
                } else {
                    onArtifactDownload(item)
                }
            }
            artifactCard.isEnabled = true
            artifactAction.isEnabled = true
            artifactCard.alpha = 1.0f
            artifactAction.alpha = 1.0f
            artifactCard.isClickable = true
            artifactAction.isClickable = true
            artifactCard.setOnClickListener(clickListener)
            artifactAction.setOnClickListener(clickListener)
        }
    }
}

internal object ChatMessageDiffCallback : DiffUtil.ItemCallback<ChatMessage>() {
    override fun areItemsTheSame(oldItem: ChatMessage, newItem: ChatMessage): Boolean {
        return oldItem.id == newItem.id
    }

    override fun areContentsTheSame(oldItem: ChatMessage, newItem: ChatMessage): Boolean {
        return oldItem == newItem
    }
}

private fun dp(context: android.content.Context, value: Int): Int {
    return (value * context.resources.displayMetrics.density).toInt()
}
