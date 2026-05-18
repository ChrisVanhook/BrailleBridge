import { useState, useRef, useEffect, useCallback } from 'react';
import './App.css';
import * as api from './api.js';

const LOCAL_STORAGE_KEY = 'braille_saved_conversations';
const ROLLING_CONTEXT_LIMIT = 4;
const MIN_RECORDING_DURATION_MS = 1000;
const MIN_RECORDING_BYTES = 1000;
const preferredMimeTypes = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/mp4',
  'audio/ogg;codecs=opus'
];

const compactContextText = (text, maxLength = 700) => {
  const normalized = (text || '').replace(/\s+/g, ' ').trim();
  if (normalized.length <= maxLength) return normalized;
  return `${normalized.slice(0, maxLength).trim()}...`;
};

const buildReplyContext = (entries) => {
  const recentEntries = entries.slice(-ROLLING_CONTEXT_LIMIT).map((entry) => ({
    type: entry.type,
    text: compactContextText(entry.text, 500),
    ...(entry.typed_reply ? { typed_reply: compactContextText(entry.typed_reply, 200) } : {})
  }));
  const incomingEntries = entries.filter((entry) => entry.type === 'braille_output').slice(-2);

  if (recentEntries.length === 0 && incomingEntries.length === 0) {
    return null;
  }

  return {
    recent_incoming: compactContextText(
      incomingEntries.map((entry) => entry.raw_transcript || entry.text).filter(Boolean).join('\n\n')
    ),
    recent_braille_output: compactContextText(
      incomingEntries.map((entry) => entry.text).filter(Boolean).join('\n\n')
    ),
    recent_entries: recentEntries
  };
};

const formatDateId = (date) => {
  const pad = (value) => String(value).padStart(2, '0');
  return `${date.getFullYear()}_${pad(date.getMonth() + 1)}_${pad(date.getDate())}_${pad(date.getHours())}${pad(date.getMinutes())}${pad(date.getSeconds())}`;
};

function App() {
  const [backendConnected, setBackendConnected] = useState(null);
  const [isLoggingActive, setIsLoggingActive] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [currentConversation, setCurrentConversation] = useState(null);
  const [savedConversations, setSavedConversations] = useState([]);
  const [rollingContext, setRollingContext] = useState([]);
  const [replayMode, setReplayMode] = useState(false);
  const [replayConversation, setReplayConversation] = useState(null);
  const [replayIndex, setReplayIndex] = useState(-1);
  const [brailleOutput, setBrailleOutput] = useState('');
  const [spokenReplyOutput, setSpokenReplyOutput] = useState('');
  const [replyInput, setReplyInput] = useState('');
  const [replySource, setReplySource] = useState('');
  const [loadingMessage, setLoadingMessage] = useState('');
  const [isProcessingAudio, setIsProcessingAudio] = useState(false);
  const [isProcessingReply, setIsProcessingReply] = useState(false);
  const [recordingDuration, setRecordingDuration] = useState(0);
  const [toneEnabled, setToneEnabled] = useState(true);
  const [speakerEnabled, setSpeakerEnabled] = useState(false);
  const [summarizationEnabled, setSummarizationEnabled] = useState(true);
  const [compactBrailleMode, setCompactBrailleMode] = useState(false);
  const [verboseExpansion, setVerboseExpansion] = useState(false);
  const [error, setError] = useState('');
  const [brailleSource, setBrailleSource] = useState('');
  const [brailleMode, setBrailleMode] = useState('Summarized');
  const mediaRecorderRef = useRef(null);
  const streamRef = useRef(null);
  const audioChunksRef = useRef([]);
  const recordingStartTimeRef = useRef(null);
  const recordingTimerRef = useRef(null);
  const errorTimerRef = useRef(null);
  const uploadAbortControllerRef = useRef(null);

  const checkBackendStatus = async () => {
    const result = await api.healthCheck();
    setBackendConnected(result.connected);
    if (!result.connected) {
      setError('Backend not connected. Some features may not work.');
    }
  };

  const loadSavedConversations = () => {
    try {
      const saved = JSON.parse(localStorage.getItem(LOCAL_STORAGE_KEY) || '[]');
      setSavedConversations(Array.isArray(saved) ? saved : []);
    } catch {
      setSavedConversations([]);
    }
  };

  const persistSavedConversations = (conversations) => {
    setSavedConversations(conversations);
    localStorage.setItem(LOCAL_STORAGE_KEY, JSON.stringify(conversations));
  };

  const handleError = useCallback((message) => {
    if (errorTimerRef.current) clearTimeout(errorTimerRef.current);
    setError(message);
    errorTimerRef.current = setTimeout(() => setError(''), 5000);
  }, []);

  const createConversation = () => {
    const now = new Date();
    const conversation = {
      convo_id: `convo_${formatDateId(now)}`,
      created_at: now.toISOString(),
      entries: []
    };
    setCurrentConversation(conversation);
    setIsLoggingActive(true);
    setReplayMode(false);
    setReplayConversation(null);
    setReplayIndex(-1);
    setBrailleOutput('');
    setSpokenReplyOutput('');
    setReplySource('');
    setBrailleSource('');
    setBrailleMode(summarizationEnabled ? 'Summarized' : 'Full');
  };

  const appendConversationEntry = useCallback((type, text, source, metadata = {}) => {
    if (!isLoggingActive) return;
    setCurrentConversation((prev) => {
      if (!prev) return prev;
      const nextEntry = {
        id: prev.entries.length + 1,
        type,
        text,
        source: source || 'unknown',
        timestamp: new Date().toISOString(),
        ...metadata  // Spread additional metadata fields like raw_transcript, typed_reply
      };
      return { ...prev, entries: [...prev.entries, nextEntry] };
    });
  }, [isLoggingActive]);

  const saveConversation = useCallback(() => {
    if (!currentConversation || currentConversation.entries.length === 0) {
      handleError('No conversation entries to save.');
      return;
    }

    setLoadingMessage('Saving conversation...');
    const existingIndex = savedConversations.findIndex((c) => c.convo_id === currentConversation.convo_id);
    const updated = existingIndex >= 0
      ? savedConversations.map((c) => c.convo_id === currentConversation.convo_id ? currentConversation : c)
      : [currentConversation, ...savedConversations];

    persistSavedConversations(updated);
    setTimeout(() => setLoadingMessage(''), 500);
  }, [currentConversation, savedConversations, handleError]);

  const selectConversation = (convoId) => {
    const selected = savedConversations.find((c) => c.convo_id === convoId);
    if (!selected) return;
    setReplayConversation(selected);
    setReplayIndex(0);
    setReplayMode(true);
    setError('');
  };

  const exitReplayMode = () => {
    setReplayMode(false);
    setReplayConversation(null);
    setReplayIndex(-1);
  };

  const getReplayEntry = () => {
    if (!replayConversation || replayIndex < 0 || replayIndex >= replayConversation.entries.length) {
      return null;
    }
    return replayConversation.entries[replayIndex];
  };

  const processAudioResponse = useCallback((data) => {
    const results = data.evaluation_results || data.results || data.segments || [];
    if (results.length === 0) {
      throw new Error('Audio processing returned no segments.');
    }

    const segmentTexts = results.map((result) => {
      if (summarizationEnabled) {
        return result.summary || result.raw_text || result.transcript || '';
      }
      return result.raw_text || result.transcript || result.summary || '';
    });

    // Extract raw transcripts for context/debugging
    const rawTranscripts = results.map((result) => result.raw_text || result.transcript || '');
    const rawTranscriptFull = rawTranscripts.join('\n\n').trim();

    const compactText = (text) => {
      const normalized = text.replace(/\s+/g, ' ').trim();
      return compactBrailleMode && normalized.length > 320 ? `${normalized.slice(0, 320).trim()}…` : normalized;
    };

    const joinedText = compactText(segmentTexts.join('\n\n').trim());
    const transcriptionSource = results[0]?.metrics?.transcription_source || results[0]?.transcription_source || 'unknown';

    setReplayMode(false);
    setReplayConversation(null);
    setReplayIndex(-1);
    setBrailleOutput(joinedText);
    setBrailleSource(transcriptionSource);
    setBrailleMode(summarizationEnabled ? 'Summarized' : 'Full');

    // Update rolling context for reply expansion (independent of logging)
    setRollingContext((prev) => {
      const newEntry = {
        type: 'braille_output',
        text: joinedText,
        raw_transcript: rawTranscriptFull
      };
      const updated = [...prev, newEntry];
      return updated.slice(-ROLLING_CONTEXT_LIMIT);
    });

    if (currentConversation) {
      appendConversationEntry('braille_output', joinedText, transcriptionSource, {
        raw_transcript: rawTranscriptFull
      });
    }
  }, [summarizationEnabled, compactBrailleMode, currentConversation, appendConversationEntry]);

  const uploadAudio = useCallback(async (file) => {
    setIsProcessingAudio(true);
    setLoadingMessage('Uploading audio...');

    try {
      const data = await api.uploadAudioEvaluation(file);
      processAudioResponse(data);
    } catch (err) {
      handleError(`Failed to upload audio: ${err.message}`);
    } finally {
      setIsProcessingAudio(false);
      setLoadingMessage('');
    }
  }, [handleError, processAudioResponse]);

  const uploadRecordedAudio = useCallback(async (blob) => {
    const controller = new AbortController();
    uploadAbortControllerRef.current = controller;
    setIsProcessingAudio(true);
    setLoadingMessage('Processing recorded audio...');

    try {
      const data = await api.uploadRecordedAudio(blob, controller.signal);
      processAudioResponse(data);
    } catch (err) {
      if (err.name === 'AbortError') return;
      handleError(`Failed to transcribe recorded audio: ${err.message}`);
    } finally {
      setIsProcessingAudio(false);
      setLoadingMessage('');
      uploadAbortControllerRef.current = null;
    }
  }, [handleError, processAudioResponse]);

  const expandReply = useCallback(async () => {
    if (!replyInput.trim()) {
      handleError('Please type a reply before expanding.');
      return;
    }

    setIsProcessingReply(true);
    setLoadingMessage('Expanding reply...');

    try {
      const context = buildReplyContext(rollingContext);

      const data = await api.expandReply(replyInput, context);
      setSpokenReplyOutput(data.expanded_text);
      setReplySource(data.reply_source || 'unknown');
      setRollingContext((prev) => {
        const updated = [
          ...prev,
          {
            type: 'spoken_reply',
            text: data.expanded_text,
            typed_reply: replyInput
          }
        ];
        return updated.slice(-ROLLING_CONTEXT_LIMIT);
      });

      if (currentConversation) {
        appendConversationEntry('spoken_reply', data.expanded_text, data.reply_source, {
          typed_reply: replyInput
        });
      }

      if ('speechSynthesis' in window) {
        const utterance = new SpeechSynthesisUtterance(data.expanded_text);
        window.speechSynthesis.speak(utterance);
      }
    } catch (err) {
      handleError(`Failed to expand reply: ${err.message}`);
    } finally {
      setIsProcessingReply(false);
      setLoadingMessage('');
    }
  }, [replyInput, rollingContext, handleError, currentConversation, appendConversationEntry]);

  const handleReplyKeyDown = useCallback((event) => {
    if (event.altKey && event.key === 'Enter') {
      event.preventDefault();
      expandReply();
    }
  }, [expandReply]);

  const startConversationLog = () => {
    if (!isLoggingActive) {
      createConversation();
    }
  };

  const stopConversationLog = () => {
    setIsLoggingActive(false);
  };

  const startRecording = useCallback(async () => {
    if (!backendConnected) {
      handleError('Backend not connected. Cannot record audio.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const selectedMimeType = preferredMimeTypes.find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = selectedMimeType
        ? new MediaRecorder(stream, { mimeType: selectedMimeType })
        : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;
      audioChunksRef.current = [];
      recordingStartTimeRef.current = Date.now();
      setRecordingDuration(0);

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      recorder.onstop = async () => {
        const durationMs = recordingStartTimeRef.current ? Date.now() - recordingStartTimeRef.current : 0;
        recordingStartTimeRef.current = null;
        if (recordingTimerRef.current) {
          clearInterval(recordingTimerRef.current);
          recordingTimerRef.current = null;
        }

        const blobType = recorder.mimeType || selectedMimeType || 'audio/webm';
        const blob = new Blob(audioChunksRef.current, { type: blobType });
        audioChunksRef.current = [];
        if (streamRef.current) {
          streamRef.current.getTracks().forEach((track) => track.stop());
          streamRef.current = null;
        }

        setRecordingDuration(0);
        setIsRecording(false);

        if (durationMs < MIN_RECORDING_DURATION_MS || blob.size < MIN_RECORDING_BYTES) {
          handleError('Recording was too short or no audio was captured. Please try again.');
          setLoadingMessage('');
          return;
        }

        await uploadRecordedAudio(blob);
      };

      recorder.start(1000);
      setIsRecording(true);
      setLoadingMessage('Recording...');
      recordingTimerRef.current = setInterval(() => {
        if (recordingStartTimeRef.current) {
          setRecordingDuration(Math.floor((Date.now() - recordingStartTimeRef.current) / 1000));
        }
      }, 1000);
    } catch (err) {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
      }
      handleError(`Failed to start recording: ${err.message}`);
    }
  }, [backendConnected, handleError, uploadRecordedAudio]);

  const stopRecording = useCallback(() => {
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state === 'recording') {
      recorder.requestData();
      recorder.stop();
    }
  }, []);

  const loadSavedConversationsOptions = () => savedConversations.map((conversation) => (
    <option key={conversation.convo_id} value={conversation.convo_id}>
      {conversation.convo_id} ({conversation.entries.length} entries)
    </option>
  ));

  const currentReplayEntry = getReplayEntry();
  const replayStatus = replayMode && replayConversation
    ? `Replay mode: ${replayConversation.convo_id} — entry ${replayIndex + 1} of ${replayConversation.entries.length}`
    : '';

  // Ref so the shortcut handler always reads the latest values without re-registering
  const shortcutStateRef = useRef({});
  shortcutStateRef.current = { isRecording, isProcessingAudio, replayMode, replayConversation, startRecording, stopRecording, saveConversation };

  useEffect(() => {
    checkBackendStatus();
    loadSavedConversations();
  }, []);

  useEffect(() => {
    const handleShortcut = (event) => {
      if (!event.altKey || event.ctrlKey || event.metaKey) return;
      const key = event.key.toLowerCase();
      const { isRecording, isProcessingAudio, replayMode, replayConversation, startRecording, stopRecording, saveConversation } = shortcutStateRef.current;

      if (key === 'r') {
        event.preventDefault();
        if (isProcessingAudio) return;
        if (isRecording) stopRecording(); else startRecording();
      }
      if (key === 's') {
        event.preventDefault();
        saveConversation();
      }
      if (key === 'n' && replayMode) {
        event.preventDefault();
        setReplayIndex((idx) => Math.min((replayConversation?.entries.length || 1) - 1, idx + 1));
      }
      if (key === 'p' && replayMode) {
        event.preventDefault();
        setReplayIndex((idx) => Math.max(0, idx - 1));
      }
    };

    window.addEventListener('keydown', handleShortcut);
    return () => window.removeEventListener('keydown', handleShortcut);
  }, []);

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
      }
      if (recordingTimerRef.current) {
        clearInterval(recordingTimerRef.current);
      }
      if (uploadAbortControllerRef.current) {
        uploadAbortControllerRef.current.abort();
      }
    };
  }, []);

  return (
    <div className="app">
      <header className="page-header">
        <div>
          <p className="eyebrow">BrailleBridge</p>
          <h1>Assistive Communication</h1>
        </div>
        <div className="status-strip" aria-label="Application status">
          <div className={`status-pill ${backendConnected ? 'status-ok' : 'status-warn'}`}>
            {backendConnected === null ? 'Checking backend…' : backendConnected ? 'Backend connected' : 'Backend unavailable'}
          </div>
          {isLoggingActive && <div className="status-pill status-active">Conversation logging: active</div>}
          {!isLoggingActive && currentConversation && <div className="status-pill status-paused">Conversation logging: stopped</div>}
          {!currentConversation && <div className="status-pill status-inactive">No active conversation log</div>}
          {isRecording && <div className="status-pill status-recording">Recording{recordingDuration > 0 ? ` ${recordingDuration}s` : '...'}</div>}
        </div>
      </header>

      {error && <div className="message-bar error" role="alert">{error}</div>}
      {loadingMessage && <div className="message-bar loading" role="status">{loadingMessage}</div>}
      {replayMode && replayStatus && <div className="message-bar replay" role="status">{replayStatus}</div>}

      <main>
        <div className="main-grid">
          <section className="panel card" aria-labelledby="braille-heading">
            <div className="panel-title-row">
              <div>
                <p className="panel-eyebrow">Incoming conversation</p>
                <h2 id="braille-heading">Braille Reader</h2>
              </div>
              <div className="badge-group">
                <span className="badge">{brailleMode}</span>
                {brailleSource && <span className="badge">Source: {brailleSource}</span>}
              </div>
            </div>
            <div className="output-window" aria-live="polite" tabIndex={0}>
              {replayMode
                ? currentReplayEntry?.type === 'braille_output'
                  ? currentReplayEntry.text
                  : 'No braille output for this replay entry.'
                : brailleOutput || 'Upload or record one audio file to populate the Braille Reader.'}
            </div>
          </section>

          <section className="panel card" aria-labelledby="spoken-heading">
            <div className="panel-title-row">
              <div>
                <p className="panel-eyebrow">Outgoing shorthand</p>
                <h2 id="spoken-heading">Voice Output</h2>
              </div>
              <div className="badge-group">
                {verboseExpansion && <span className="badge">Verbose</span>}
                {replySource && <span className="badge">Source: {replySource}</span>}
              </div>
            </div>
            <div className="output-window" aria-live="polite" tabIndex={0}>
              {replayMode
                ? currentReplayEntry?.type === 'spoken_reply'
                  ? currentReplayEntry.text
                  : 'No spoken reply for this replay entry.'
                : spokenReplyOutput || 'Type a shorthand reply below and expand it into natural language.'}
            </div>
          </section>
        </div>

        <section className="panel reply-panel" aria-labelledby="reply-heading">
          <div className="panel-title-row">
            <div>
              <h2 id="reply-heading">Type Reply</h2>
              <p className="panel-copy">Enter a brief shorthand reply for the system to expand.</p>
            </div>
            <p className="shortcut-note">Alt+Enter</p>
          </div>
          <textarea
            className="reply-input"
            value={replyInput}
            onChange={(e) => setReplyInput(e.target.value)}
            onKeyDown={handleReplyKeyDown}
            placeholder="mtg confirmed. bringing docs"
            aria-label="Type shorthand reply"
            disabled={isProcessingAudio || isProcessingReply}
          />
          <div className="reply-actions">
            <button
              onClick={expandReply}
              disabled={!backendConnected || isProcessingAudio || isProcessingReply || !replyInput.trim()}
            >
              Expand Reply
            </button>
          </div>
        </section>

        <div className="control-grid">
          <section className="panel card control-card" aria-labelledby="conversation-controls-heading">
            <h2 id="conversation-controls-heading">Conversation Controls</h2>
            <div className="control-buttons">
              <button onClick={startConversationLog} disabled={isLoggingActive || isProcessingAudio || isProcessingReply}>
                Start Conversation Log
              </button>
              <button onClick={stopConversationLog} disabled={!isLoggingActive || isProcessingAudio || isProcessingReply}>
                Stop Conversation Log
              </button>
              <button onClick={startRecording} disabled={!backendConnected || isRecording || isProcessingAudio || isProcessingReply}>
                Start Recording
              </button>
              <button onClick={stopRecording} disabled={!isRecording}>
                Stop Recording
              </button>
              <button onClick={saveConversation} disabled={!currentConversation || currentConversation.entries.length === 0 || isProcessingAudio || isProcessingReply}>
                Save Conversation
              </button>
            </div>
            <p className="panel-copy">Capture one recording segment per request. Generated text is logged, not audio.</p>
          </section>

          <section className="panel card control-card" aria-labelledby="options-heading">
            <h2 id="options-heading">Accessibility & Options</h2>
            <div className="option-list">
              <label>
                <input
                  type="checkbox"
                  checked={summarizationEnabled}
                  onChange={(e) => setSummarizationEnabled(e.target.checked)}
                />
                Summarize Incoming Speech
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={toneEnabled}
                  onChange={(e) => setToneEnabled(e.target.checked)}
                />
                Tone Detection
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={speakerEnabled}
                  onChange={(e) => setSpeakerEnabled(e.target.checked)}
                />
                Speaker Identification
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={verboseExpansion}
                  onChange={(e) => setVerboseExpansion(e.target.checked)}
                />
                Verbose Expansion
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={compactBrailleMode}
                  onChange={(e) => setCompactBrailleMode(e.target.checked)}
                />
                Compact Braille Mode
              </label>
            </div>
            <div className="file-upload">
              <label className="file-label">
                Upload one audio file
                <input
                  type="file"
                  accept="audio/*"
                  disabled={!backendConnected || isProcessingAudio || isProcessingReply}
                  onChange={(e) => e.target.files[0] && uploadAudio(e.target.files[0])}
                />
              </label>
            </div>
          </section>
        </div>

        <section className="panel card replay-panel" aria-labelledby="replay-heading">
          <div className="panel-title-row">
            <div>
              <h2 id="replay-heading">Saved Conversations</h2>
              <p className="panel-copy">Select a saved session and step through its generated entries.</p>
            </div>
            <p className="shortcut-note">Alt+P Previous · Alt+N Next · Alt+S Save</p>
          </div>
          <div className="replay-controls">
            <select onChange={(e) => selectConversation(e.target.value)} value={replayConversation?.convo_id || ''}>
              <option value="">Select a saved conversation</option>
              {loadSavedConversationsOptions()}
            </select>
            <button onClick={exitReplayMode} disabled={!replayMode}>Exit Replay</button>
            <button onClick={() => setReplayIndex((idx) => Math.max(0, idx - 1))} disabled={!replayMode || replayIndex <= 0}>Previous</button>
            <button onClick={() => setReplayIndex((idx) => Math.min((replayConversation?.entries.length || 1) - 1, idx + 1))} disabled={!replayMode || replayIndex >= (replayConversation?.entries.length || 1) - 1}>Next</button>
          </div>
        </section>
      </main>
    </div>
  );
}

export default App;
