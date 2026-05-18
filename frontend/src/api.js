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
    throw new Error(await getErrorMessage(response, 'Failed to upload audio'));
  }

  return await response.json();
}

export async function uploadRecordedAudio(fileOrBlob, signal) {
  const formData = new FormData();
  const ext = fileOrBlob.type?.includes('mp4') ? 'mp4' : fileOrBlob.type?.includes('wav') ? 'wav' : fileOrBlob.type?.includes('ogg') ? 'ogg' : 'webm';
  formData.append('file', fileOrBlob, `recording.${ext}`);
  formData.append('split_by_numbered_markers', 'false');

  const response = await fetch(`${API_BASE}/api/process/uploaded-audio?split_by_numbered_markers=false`, {
    method: 'POST',
    body: formData,
    signal
  });

  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Failed to process recorded audio'));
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

async function getErrorMessage(response, fallback) {
  try {
    const data = await response.json();
    return data.detail || `${fallback}: ${response.status}`;
  } catch {
    return `${fallback}: ${response.status}`;
  }
}
