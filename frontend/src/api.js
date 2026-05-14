const API_BASE = 'http://127.0.0.1:8000';

export { API_BASE };

export async function healthCheck() {
  try {
    const response = await fetch(`${API_BASE}/health`);
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const data = await response.json();
    return { connected: true, data };
  } catch (error) {
    return { connected: false, error: error.message };
  }
}

export async function startConversation(options) {
  const response = await fetch(`${API_BASE}/api/conversation/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ options })
  });

  if (!response.ok) {
    throw new Error(`Failed to start conversation: ${response.status}`);
  }

  return await response.json();
}

export async function stopConversation(conversationId) {
  const response = await fetch(`${API_BASE}/api/conversation/${conversationId}/stop`, {
    method: 'POST'
  });

  if (!response.ok) {
    throw new Error(`Failed to stop conversation: ${response.status}`);
  }

  return await response.json();
}

export async function getConversationLog(conversationId) {
  const response = await fetch(`${API_BASE}/api/conversation/${conversationId}/log`);

  if (!response.ok) {
    throw new Error(`Failed to get conversation log: ${response.status}`);
  }

  return await response.json();
}

export async function uploadAudioChunk(conversationId, blob, isFinalSentence = true, sequenceId = null) {
  const formData = new FormData();
  formData.append('chunk', blob);
  formData.append('is_final_sentence', isFinalSentence.toString());
  if (sequenceId !== null) {
    formData.append('sequence_id', sequenceId.toString());
  }

  const response = await fetch(`${API_BASE}/api/conversation/${conversationId}/audio-chunk`, {
    method: 'POST',
    body: formData
  });

  if (!response.ok) {
    throw new Error(`Failed to upload audio chunk: ${response.status}`);
  }

  return await response.json();
}

export async function uploadAudioEvaluation(file) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('evaluation_mode', 'demo');
  formData.append('split_by_numbered_markers', 'true');

  const response = await fetch(`${API_BASE}/api/process/uploaded-audio?split_by_numbered_markers=true`, {
    method: 'POST',
    body: formData
  });

  if (!response.ok) {
    throw new Error(`Failed to upload audio: ${response.status}`);
  }

  return await response.json();
}

export async function expandReply(inputText, context = null) {
  const body = {
    input_text: inputText,
    style: 'spoken_conversation',
    preserve_entities: true
  };
  if (context) {
    body.context = context;
  }

  const response = await fetch(`${API_BASE}/api/reply/expand`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });

  if (!response.ok) {
    throw new Error(`Failed to expand reply: ${response.status}`);
  }

  return await response.json();
}
