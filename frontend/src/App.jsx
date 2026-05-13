import { useState, useRef, useEffect } from 'react';
import './App.css';
import * as api from './api.js';

const getDisplayMode = ({ fullContext, speakerEnabled, toneEnabled }) => {
  if (fullContext) return 'full_context';
  if (speakerEnabled) return 'speaker';
  if (toneEnabled) return 'tone';
  return 'default';
};

const makeSegment = (result, index, modeOptions) => {
  const displayMode = getDisplayMode(modeOptions);
  const displayModes = result.display_modes || {};
  const routedText =
    displayModes[displayMode] ||
    result.screen_reader_output ||
    displayModes.default ||
    result.summary ||
    '';
  return {
    id: `${result.input_type || 'segment'}-${result.sequence_id ?? index}-${Date.now()}`,
    sequenceId: result.sequence_id ?? index,
    transcript: result.raw_text || result.transcript || '',
    screenReaderOutput: routedText,
    simulatedDisplay: routedText,
    metrics: result.metrics || {}
  };
};

const sortSegments = (segments) => (
  [...segments].sort((a, b) => a.sequenceId - b.sequenceId)
);

function SegmentList({ segments, emptyText, field, className }) {
  return (
    <div className={className}>
      {segments.length === 0 ? (
        emptyText
      ) : (
        segments.map((segment) => (
          <div className="segment" key={segment.id}>
            <p>{segment[field] || emptyText}</p>
          </div>
        ))
      )}
    </div>
  );
}

function App() {
  const [conversationId, setConversationId] = useState(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [transcriptSegments, setTranscriptSegments] = useState([]);
  const [screenReaderSegments, setScreenReaderSegments] = useState([]);
  const [displaySegments, setDisplaySegments] = useState([]);
  const [metrics, setMetrics] = useState({});
  const [toneEnabled, setToneEnabled] = useState(true);
  const [speakerEnabled, setSpeakerEnabled] = useState(false);
  const [compactSummary, setCompactSummary] = useState(false);
  const [fullContext, setFullContext] = useState(false);
  const [logEnabled, setLogEnabled] = useState(false);
  const [replyInput, setReplyInput] = useState('');
  const [expandedReply, setExpandedReply] = useState('');
  const [replySource, setReplySource] = useState('');
  const [uploadDebug, setUploadDebug] = useState({});
  const [error, setError] = useState('');
  const [backendConnected, setBackendConnected] = useState(null);
  const mediaRecorderRef = useRef(null);
  const streamRef = useRef(null);
  const sequenceRef = useRef(0);

  const checkBackendStatus = async () => {
    const result = await api.healthCheck();
    setBackendConnected(result.connected);
    if (!result.connected) {
      setError('Backend not connected. Some features may not work.');
    }
  };

  const handleError = (message) => {
    setError(message);
    setTimeout(() => setError(''), 5000);
  };

  const resetConversationOutput = () => {
    setTranscriptSegments([]);
    setScreenReaderSegments([]);
    setDisplaySegments([]);
    setMetrics({});
    setUploadDebug({});
    setError('');
    sequenceRef.current = 0;
  };

  const startConversation = async () => {
    try {
      const data = await api.startConversation({
        summarize: true,
        summary_mode: compactSummary ? 'compact' : 'balanced',
        tone_enabled: toneEnabled,
        speaker_enabled: speakerEnabled,
        log_conversation: logEnabled,
        tone_confidence_threshold: 0.65
      });
      setConversationId(data.conversation_id);
      resetConversationOutput();
      return data.conversation_id;
    } catch {
      handleError('Failed to start conversation');
      return null;
    }
  };

  const appendSegment = (segment) => {
    setTranscriptSegments(prev => sortSegments([...prev, segment]));
    setScreenReaderSegments(prev => sortSegments([...prev, segment]));
    setDisplaySegments(prev => sortSegments([...prev, segment]));
  };

  const setAllSegments = (segments) => {
    const sortedSegments = sortSegments(segments);
    setTranscriptSegments(sortedSegments);
    setScreenReaderSegments(sortedSegments);
    setDisplaySegments(sortedSegments);
  };

  const startStreaming = async () => {
    const activeConversationId = conversationId || await startConversation();
    if (!activeConversationId) return;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;

      mediaRecorder.ondataavailable = async (event) => {
        if (event.data.size > 0) {
          const sequenceId = sequenceRef.current;
          sequenceRef.current += 1;

          try {
            const data = await api.uploadAudioChunk(activeConversationId, event.data, true, sequenceId);
            if (data.pipeline_result) {
              const segment = makeSegment(
                { ...data.pipeline_result, sequence_id: data.sequence_id ?? sequenceId },
                sequenceId,
                { fullContext, speakerEnabled, toneEnabled }
              );
              appendSegment(segment);
              setMetrics(segment.metrics);
            }
          } catch {
            handleError('Failed to process audio chunk');
          }
        }
      };

      mediaRecorder.start(1000); // Record in 1-second chunks
      setIsStreaming(true);
    } catch {
      handleError('Failed to start audio recording');
    }
  };

  const stopStreaming = async () => {
    setIsStreaming(false);
    if (mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(track => track.stop());
    }

    if (conversationId) {
      try {
        await api.stopConversation(conversationId);
      } catch {
        handleError('Failed to stop conversation');
      } finally {
        setConversationId(null);
      }
    }
  };

  const uploadAudio = async (file) => {
    try {
      const data = await api.uploadAudioEvaluation(file);

      // Normalize response - backend returns evaluation_results array
      const results = data.evaluation_results || data.results || data.segments || [];
      const segmentCount = results.length;

      if (segmentCount > 0) {
        const segments = results.map((result, index) => makeSegment(
          { ...result, sequence_id: index },
          index,
          { fullContext, speakerEnabled, toneEnabled }
        ));
        const tone = results.map(r => r.tone ? `${r.tone.label} (${r.tone.confidence?.toFixed(2) || 'N/A'})` : 'N/A').join(', ');

        // Get sources from first segment (assuming all segments use same sources)
        const transcriptionSource = results[0]?.metrics?.transcription_source || results[0]?.transcription_source || 'unknown';
        const summarySource = results[0]?.summary_source || 'unknown';

        // Aggregate metrics
        const avgLatency = results.reduce((sum, r) => sum + (r.metrics?.latency_ms || 0), 0) / segmentCount;
        const avgCompression = results.reduce((sum, r) => sum + (r.metrics?.compression_ratio || 0), 0) / segmentCount;

        setAllSegments(segments);
        setMetrics({
          total_segments: segmentCount,
          average_latency_ms: avgLatency,
          average_compression_ratio: avgCompression,
          transcription_source: transcriptionSource,
          summary_source: summarySource,
          tone_summary: tone
        });

        // Set debug info
        setUploadDebug({
          endpoint: '/api/process/uploaded-audio?split_by_numbered_markers=true',
          response_status: 200,
          segment_count: segmentCount,
          transcription_source: transcriptionSource,
          summary_source: summarySource
        });
      } else {
        setUploadDebug({
          endpoint: '/api/process/uploaded-audio?split_by_numbered_markers=true',
          response_status: 200,
          segment_count: 0,
          transcription_source: 'none',
          summary_source: 'none'
        });
      }
    } catch (err) {
      setUploadDebug({
        endpoint: '/api/process/uploaded-audio?split_by_numbered_markers=true',
        response_status: err.message.includes('Failed to upload') ? err.message.split(': ')[1] : 'error',
        segment_count: 0,
        transcription_source: 'error',
        summary_source: 'error'
      });
      handleError('Failed to upload audio');
    }
  };

  const expandReply = async () => {
    try {
      const data = await api.expandReply(replyInput);
      setExpandedReply(data.expanded_text);
      setReplySource(data.reply_source);
      // Optional TTS
      if ('speechSynthesis' in window) {
        const utterance = new SpeechSynthesisUtterance(data.expanded_text);
        window.speechSynthesis.speak(utterance);
      }
    } catch {
      handleError('Failed to expand reply');
    }
  };

  useEffect(() => {
    // Check backend status on mount
    const healthCheckTask = window.setTimeout(() => {
      checkBackendStatus();
    }, 0);

    // Cleanup on unmount
    return () => {
      window.clearTimeout(healthCheckTask);
      if (streamRef.current) {
        streamRef.current.getTracks().forEach(track => track.stop());
      }
    };
  }, []);

  const runDemo = () => {
    // Mock demo data
    setAllSegments([
      {
        id: 'demo-1',
        sequenceId: 0,
        transcript: 'Hello, I need to schedule a doctor\'s appointment for next Tuesday at 2 PM. Can you help me with that?',
        screenReaderOutput: 'URG: Doctor appointment requested for Tuesday 2 PM - needs scheduling assistance',
        simulatedDisplay: 'URG: Doctor appointment requested for Tuesday 2 PM - needs scheduling assistance',
        metrics: {}
      }
    ]);
    setMetrics({
      latency_ms: 150,
      compression_ratio: 2.3,
      entity_preservation_rate: 0.85,
      transcription_source: 'demo',
      summary_source: 'demo'
    });
    setError('');
  };

  return (
    <div className="app">
      <header>
        <h1>BrailleBridge Demo</h1>
        <p>Conversational accessibility middleware for refreshable braille workflows</p>
        <div className="backend-status">
          Backend Status: <span className={backendConnected ? 'connected' : 'disconnected'}>
            {backendConnected === null ? 'Checking...' : (backendConnected ? 'Connected' : 'Not Connected')}
          </span>
        </div>
      </header>

      {error && <div className="error" role="alert">{error}</div>}

      <section className="panel" aria-labelledby="controls-heading">
        <h2 id="controls-heading">Conversation Controls</h2>
        <button onClick={startStreaming} disabled={isStreaming || !backendConnected} aria-label="Begin audio streaming">
          Begin Streaming
        </button>
        <button onClick={stopStreaming} disabled={!isStreaming} aria-label="Stop audio streaming">
          Stop Streaming
        </button>
        <button onClick={runDemo} aria-label="Run demo with mock data">
          Run Demo
        </button>
        <label>
          <input
            type="checkbox"
            checked={logEnabled}
            onChange={(e) => setLogEnabled(e.target.checked)}
          />
          Enable Conversation Logging
        </label>
        <input
          type="file"
          accept="audio/*"
          disabled={!backendConnected}
          onChange={(e) => e.target.files[0] && uploadAudio(e.target.files[0])}
          aria-label="Upload evaluation audio file"
        />
      </section>

      <section className="panel" aria-labelledby="transcript-heading">
        <h2 id="transcript-heading">Live Transcript</h2>
        <div aria-live="polite">
          <SegmentList
            segments={transcriptSegments}
            emptyText="No transcript yet"
            field="transcript"
            className="transcript"
          />
        </div>
      </section>

      <section className="panel" aria-labelledby="screen-reader-heading">
        <h2 id="screen-reader-heading">Screen Reader Output</h2>
        <div aria-live="assertive" aria-atomic="false">
          <SegmentList
            segments={screenReaderSegments}
            emptyText="No output yet"
            field="screenReaderOutput"
            className="screen-reader-output"
          />
        </div>
      </section>

      <section className="panel" aria-labelledby="toggles-heading">
        <h2 id="toggles-heading">Context Toggles</h2>
        <label>
          <input
            type="checkbox"
            checked={toneEnabled}
            onChange={(e) => setToneEnabled(e.target.checked)}
          />
          Tone
        </label>
        <label>
          <input
            type="checkbox"
            checked={speakerEnabled}
            onChange={(e) => setSpeakerEnabled(e.target.checked)}
          />
          Speaker
        </label>
        <label>
          <input
            type="checkbox"
            checked={compactSummary}
            onChange={(e) => setCompactSummary(e.target.checked)}
          />
          Compact Summary
        </label>
        <label>
          <input
            type="checkbox"
            checked={fullContext}
            onChange={(e) => setFullContext(e.target.checked)}
          />
          Full Context
        </label>
      </section>

      <section className="panel" aria-labelledby="simulated-heading">
        <h2 id="simulated-heading">Simulated Display</h2>
        <SegmentList
          segments={displaySegments}
          emptyText="No display output"
          field="simulatedDisplay"
          className="simulated-display"
        />
      </section>

      <section className="panel" aria-labelledby="reply-heading">
        <h2 id="reply-heading">Typed Reply</h2>
        <textarea
          value={replyInput}
          onChange={(e) => setReplyInput(e.target.value)}
          placeholder="Type your reply here"
          aria-label="Reply input text"
        />
        <button onClick={expandReply} disabled={!backendConnected} aria-label="Expand reply for speech">
          Expand Reply
        </button>
      </section>

      <section className="panel" aria-labelledby="speech-heading">
        <h2 id="speech-heading">Expanded Speech Output</h2>
        <div className="expanded-reply">{expandedReply || 'No expanded reply yet'}</div>
      </section>

      <section className="panel" aria-labelledby="metrics-heading">
        <h2 id="metrics-heading">Metrics</h2>
        <div className="metrics">
          <p>Total Segments: {metrics.total_segments || 'N/A'}</p>
          <p>Latency: {metrics.latency_ms !== undefined ? metrics.latency_ms + ' ms' : 'N/A'}</p>
          <p>Average Latency: {metrics.average_latency_ms !== undefined ? metrics.average_latency_ms.toFixed(0) + ' ms' : 'N/A'}</p>
          <p>Compression Ratio: {metrics.compression_ratio !== undefined ? metrics.compression_ratio.toFixed(2) : 'N/A'}</p>
          <p>Average Compression Ratio: {metrics.average_compression_ratio !== undefined ? metrics.average_compression_ratio.toFixed(2) : 'N/A'}</p>
          <p>Entity Preservation: {metrics.entity_preservation_rate !== undefined ? metrics.entity_preservation_rate.toFixed(2) : 'N/A'}</p>
          <p>Transcription Source: {metrics.transcription_source || 'N/A'}</p>
          <p>Summary Source: {metrics.summary_source || 'N/A'}</p>
          <p>Reply Expansion Source: {replySource || 'N/A'}</p>
        </div>
      </section>

      <section className="panel" aria-labelledby="debug-heading">
        <h2 id="debug-heading">Upload Debug</h2>
        <div className="metrics">
          <p>Endpoint: {uploadDebug.endpoint || 'N/A'}</p>
          <p>Response Status: {uploadDebug.response_status || 'N/A'}</p>
          <p>Segment Count: {uploadDebug.segment_count || 'N/A'}</p>
          <p>Transcription Source: {uploadDebug.transcription_source || 'N/A'}</p>
          <p>Summary Source: {uploadDebug.summary_source || 'N/A'}</p>
        </div>
      </section>
    </div>
  );
}

export default App;
