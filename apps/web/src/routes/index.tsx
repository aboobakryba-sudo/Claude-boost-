import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import {
  deleteApiV1MeetingsMeetingId,
  getApiV1Meetings,
  getApiV1MeetingsMeetingId,
  getApiV1SettingsStatus,
  postApiV1Meetings,
  postApiV1MeetingsMeetingIdChat,
  postApiV1MeetingsMeetingIdEnd,
} from "@/api/generated";
import type {
  AssessmentResponse,
  MeetingCreate,
  MeetingResponse,
  ProviderTelemetry,
  SettingsStatus,
} from "@/api/generated";
import { unwrap } from "@/api/unwrap";
import { meetingAudioUrl, webSocketUrl } from "@/api/urls";
import { AssessmentView } from "@/components/assessment";
import { DemoPanel } from "@/components/demo-panel";
import { DocumentsPanel } from "@/components/documents-panel";
import { ProactiveCoaching } from "@/components/proactive-coaching";
import { SettingsPanel } from "@/components/settings-panel";
import type { ProactiveSuggestion } from "@/components/proactive-coaching";
import { ProviderTelemetryView } from "@/components/provider-telemetry";

type Capture = {
  stop: () => Promise<Blob>;
};

type CoachingProfile = NonNullable<MeetingCreate["coaching_profile"]>;

const PROFILE_OPTIONS: { value: CoachingProfile; label: string }[] = [
  { value: "general", label: "Général" },
  { value: "qhse", label: "QHSE" },
  { value: "rail", label: "Expertise ferroviaire" },
  { value: "management", label: "Management" },
  { value: "negotiation", label: "Négociation" },
  { value: "interview", label: "Entretien professionnel" },
  { value: "training", label: "Formation" },
];

const isCoachingProfile = (value: string | undefined): value is CoachingProfile =>
  PROFILE_OPTIONS.some((option) => option.value === value);

const MeetingCoachPage = () => {
  const [meetings, setMeetings] = useState<MeetingResponse[]>([]);
  const [current, setCurrent] = useState<MeetingResponse | null>(null);
  const [title, setTitle] = useState("Réunion");
  const [profile, setProfile] = useState<CoachingProfile>("general");
  const [transcript, setTranscript] = useState("");
  const [proactive, setProactive] = useState<ProactiveSuggestion[]>([]);
  const [chatTelemetry, setChatTelemetry] = useState<ProviderTelemetry | null>(null);
  const [transcriptionTelemetry, setTranscriptionTelemetry] = useState<ProviderTelemetry | null>(null);
  const [settingsStatus, setSettingsStatus] = useState<SettingsStatus | null>(null);
  const [message, setMessage] = useState("");
  const [recording, setRecording] = useState(false);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const captureRef = useRef<Capture | null>(null);

  useEffect(() => {
    unwrap(getApiV1Meetings({ throwOnError: true }))
      .then(setMeetings)
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Erreur de chargement"));
  }, []);

  useEffect(() => {
    unwrap(getApiV1SettingsStatus({ throwOnError: true }))
      .then(setSettingsStatus)
      .catch(() => setSettingsStatus(null));
  }, []);

  const openMeeting = async (meetingId: string) => {
    try {
      const meeting = await unwrap(
        getApiV1MeetingsMeetingId({ path: { meeting_id: meetingId }, throwOnError: true }),
      );
      setCurrent(meeting);
      setTranscript(meeting.transcript);
      setProfile(isCoachingProfile(meeting.coaching_profile) ? meeting.coaching_profile : "general");
      setProactive([]);
      setChatTelemetry(null);
      setTranscriptionTelemetry(null);
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Ouverture impossible");
    }
  };

  const loadDemo = (meeting: MeetingResponse, suggestions: ProactiveSuggestion[]) => {
    if (captureRef.current) {
      void captureRef.current.stop();
      captureRef.current = null;
    }
    setCurrent(meeting);
    setTranscript(meeting.transcript);
    setProactive(suggestions);
    setProfile(isCoachingProfile(meeting.coaching_profile) ? meeting.coaching_profile : "general");
    setChatTelemetry(null);
    setTranscriptionTelemetry(null);
    setRecording(false);
    setError(null);
  };

  const startCapture = async (meetingId: string) => {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const audioContext = new AudioContext({ sampleRate: 16000 });
    const source = audioContext.createMediaStreamSource(stream);
    const processor = audioContext.createScriptProcessor(4096, 1, 1);
    const socket = new WebSocket(
      webSocketUrl(`/api/v1/meetings/${encodeURIComponent(meetingId)}/transcription`),
    );
    const chunks: Blob[] = [];
    const recorder = new MediaRecorder(stream);

    socket.onmessage = (event) => {
      const data = JSON.parse(String(event.data)) as {
        type: string;
        text?: string;
        message?: string;
        kind?: string;
        source?: string;
        fallback?: boolean;
        assessment?: AssessmentResponse | null;
        latency_ms?: number | null;
        cost_amount?: number | null;
        cost_currency?: string | null;
        cost_note?: string | null;
        upstream_provider?: string | null;
        provider?: string;
      };
      if (data.type === "transcript" || data.type === "done") {
        setTranscript(data.text ?? "");
        if (data.provider) {
          setTranscriptionTelemetry({
            provider: data.provider,
            latency_ms: data.latency_ms ?? null,
            cost_amount: data.cost_amount ?? null,
            cost_currency: data.cost_currency ?? null,
            cost_note: data.cost_note ?? "",
            fallback: false,
          });
        }
      } else if (data.type === "coach") {
        const text = data.text ?? data.message;
        if (text) {
          setProactive((current) => [
            ...current,
            {
              kind: data.kind ?? "speaking",
              text,
              source: data.source,
              fallback: data.fallback,
              assessment: data.assessment,
              latency_ms: data.latency_ms,
              cost_amount: data.cost_amount,
              cost_currency: data.cost_currency,
              cost_note: data.cost_note,
              upstream_provider: data.upstream_provider,
            },
          ].slice(-6));
        }
      } else if (data.type === "error") {
        setError(data.message ?? "Transcription impossible");
      }
    };
    socket.onerror = () => setError("Transcription impossible");

    processor.onaudioprocess = (event) => {
      if (socket.readyState !== WebSocket.OPEN) {
        return;
      }
      const input = event.inputBuffer.getChannelData(0);
      const pcm = new Int16Array(input.length);
      for (let index = 0; index < input.length; index += 1) {
        const sample = Math.max(-1, Math.min(1, input[index] ?? 0));
        pcm[index] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
      }
      socket.send(pcm.buffer);
    };

    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) {
        chunks.push(event.data);
      }
    };
    recorder.start();
    source.connect(processor);
    processor.connect(audioContext.destination);

    captureRef.current = {
      stop: async () => {
        const finished = new Promise<void>((resolve) => {
          if (socket.readyState !== WebSocket.OPEN) {
            resolve();
            return;
          }
          const timeout = window.setTimeout(resolve, 120000);
          socket.addEventListener("message", (event) => {
            try {
              const data = JSON.parse(String(event.data)) as { type?: string };
              if (data.type === "done" || data.type === "error") {
                window.clearTimeout(timeout);
                resolve();
              }
            } catch {
              return;
            }
          });
          socket.send(JSON.stringify({ type: "end" }));
        });
        processor.disconnect();
        source.disconnect();
        stream.getTracks().forEach((track) => track.stop());
        await audioContext.close();
        await finished;
        socket.close();
        return new Promise<Blob>((resolve) => {
          recorder.onstop = () => resolve(new Blob(chunks, { type: recorder.mimeType || "audio/webm" }));
          recorder.stop();
        });
      },
    };
  };

  const startMeeting = async (event: FormEvent) => {
    event.preventDefault();
    if (!consent) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const meeting = await unwrap(
        postApiV1Meetings({
          body: { title, coaching_profile: profile, consent_given: consent },
          throwOnError: true,
        }),
      );
      setCurrent(meeting);
      setTranscript("");
      setProactive([]);
      setChatTelemetry(null);
      setTranscriptionTelemetry(null);
      await startCapture(meeting.id);
      setRecording(true);
      const refreshed = await unwrap(getApiV1Meetings({ throwOnError: true }));
      setMeetings(refreshed);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Démarrage impossible");
    } finally {
      setBusy(false);
    }
  };

  const endMeeting = async () => {
    if (!current) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const capture = captureRef.current;
      captureRef.current = null;
      if (capture) {
        const audio = await capture.stop();
        const response = await fetch(meetingAudioUrl(current.id), {
          method: "POST",
          headers: { "Content-Type": audio.type || "audio/webm" },
          body: audio,
          credentials: "include",
        });
        if (!response.ok) {
          throw new Error("Envoi de l’audio impossible");
        }
      }
      const ended = await unwrap(
        postApiV1MeetingsMeetingIdEnd({ path: { meeting_id: current.id }, throwOnError: true }),
      );
      setCurrent(ended);
      setTranscript(ended.transcript);
      setRecording(false);
      const refreshed = await unwrap(getApiV1Meetings({ throwOnError: true }));
      setMeetings(refreshed);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Fin de réunion impossible");
    } finally {
      setBusy(false);
    }
  };

  const deleteCurrentMeeting = async () => {
    if (!current || !window.confirm("Supprimer cette réunion, son transcript et son audio ?")) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await deleteApiV1MeetingsMeetingId({
        path: { meeting_id: current.id },
        throwOnError: true,
      });
      setMeetings((items) => items.filter((item) => item.id !== current.id));
      setCurrent(null);
      setTranscript("");
      setProactive([]);
      setChatTelemetry(null);
      setTranscriptionTelemetry(null);
      setRecording(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Suppression impossible");
    } finally {
      setBusy(false);
    }
  };

  const sendMessage = async (event: FormEvent) => {
    event.preventDefault();
    if (!current || message.trim() === "") {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const response = await unwrap(
        postApiV1MeetingsMeetingIdChat({
          path: { meeting_id: current.id },
          body: { message },
          throwOnError: true,
        }),
      );
      setChatTelemetry(response.telemetry ?? null);
      const refreshed = await unwrap(
        getApiV1MeetingsMeetingId({ path: { meeting_id: current.id }, throwOnError: true }),
      );
      setCurrent(refreshed);
      setMessage("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Message impossible");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto flex min-h-full max-w-7xl flex-col gap-4 p-4 sm:gap-6 sm:p-6">
      <header>
        <h1 className="text-2xl font-semibold sm:text-3xl">Meeting Coach</h1>
        <p className="mt-1 text-sm text-gray-600">
          Micro, transcription française, coaching discret et compte rendu.
        </p>
        <p className="mt-2 text-xs text-gray-500">
          Enregistrement avec accord et échanges limités à votre compte.
        </p>
      </header>

      {error ? <p className="rounded bg-red-50 p-3 text-sm text-red-700">{error}</p> : null}

      <DemoPanel demoMode={settingsStatus?.demo_mode ?? false} onLoadDemo={loadDemo} />

      <div className="grid gap-4 lg:grid-cols-[280px_minmax(0,1fr)] lg:gap-6">
        <aside className="flex min-w-0 flex-col gap-4">
          <form onSubmit={startMeeting} className="flex flex-col gap-2">
            <label htmlFor="meeting-title" className="text-sm font-medium">
              Nouvelle réunion
            </label>
            <input
              id="meeting-title"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              className="rounded border p-2"
            />
            <label htmlFor="coaching-profile" className="text-sm font-medium">
              Profil de coaching
            </label>
            <select
              id="coaching-profile"
              value={profile}
              onChange={(event) => setProfile(event.target.value as CoachingProfile)}
              className="rounded border p-2"
            >
              {PROFILE_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <label className="flex items-start gap-2 text-sm text-gray-700">
              <input
                type="checkbox"
                checked={consent}
                onChange={(event) => setConsent(event.target.checked)}
                className="mt-1"
              />
              <span>J’ai informé les participants et obtenu leur accord pour cet enregistrement.</span>
            </label>
            <button
              type="submit"
              disabled={busy || !consent}
              className="rounded bg-black px-3 py-2 text-white disabled:opacity-50"
            >
              {busy ? "Chargement…" : "Démarrer l’enregistrement"}
            </button>
          </form>

          <section>
            <h2 className="mb-2 text-sm font-medium">Historique des réunions</h2>
            <ul className="flex max-h-64 flex-col gap-1 overflow-auto">
              {meetings.map((meeting) => (
                <li key={meeting.id}>
                  <button
                    type="button"
                    onClick={() => openMeeting(meeting.id)}
                    className="w-full rounded border p-2 text-left text-sm hover:bg-gray-50"
                  >
                    <span className="font-medium">{meeting.title}</span>
                    <span className="ml-2 text-xs text-gray-500">{meeting.status}</span>
                    <span className="mt-1 block text-xs text-gray-500">{meeting.coaching_profile}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>

          <SettingsPanel status={settingsStatus} onStatusChange={setSettingsStatus} />

          <DocumentsPanel />
        </aside>

        <section className="flex min-w-0 flex-col gap-4">
          {current ? (
            <>
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-xl font-semibold">{current.title}</h2>
                  <p className="text-sm text-gray-500">
                    {current.status} · {current.coaching_profile}
                  </p>
                </div>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <button
                    type="button"
                    onClick={endMeeting}
                    disabled={busy || current.status === "ended"}
                    className="rounded border px-3 py-2 text-sm disabled:opacity-50"
                  >
                    {recording ? "Arrêter et générer le compte rendu" : "Générer le compte rendu"}
                  </button>
                  <button
                    type="button"
                    onClick={deleteCurrentMeeting}
                    disabled={busy}
                    className="rounded border px-3 py-2 text-sm text-red-700 disabled:opacity-50"
                  >
                    Supprimer
                  </button>
                </div>
              </div>

              {current.audio_available ? (
                <a href={meetingAudioUrl(current.id)} download className="text-sm text-blue-700 underline">
                  Télécharger l’enregistrement audio
                </a>
              ) : null}

              <div>
                <h3 className="mb-1 text-sm font-medium">Transcription en direct</h3>
                <pre className="max-h-60 overflow-auto whitespace-pre-wrap break-words rounded bg-gray-50 p-3 text-sm">
                  {transcript || "L’audio transcrit apparaîtra ici."}
                </pre>
                {transcriptionTelemetry ? <ProviderTelemetryView telemetry={transcriptionTelemetry} /> : null}
              </div>

              <ProactiveCoaching suggestions={proactive} />

              <div>
                <h3 className="mb-1 text-sm font-medium">Coach</h3>
                <div className="flex max-h-56 flex-col gap-2 overflow-auto rounded border p-3">
                  {(current.messages ?? []).map((entry) => (
                    <p key={entry.id} className="text-sm">
                      <span className="font-medium">{entry.role === "user" ? "Vous" : "Coach"} : </span>
                      {entry.content}
                    </p>
                  ))}
                </div>
                {chatTelemetry ? <ProviderTelemetryView telemetry={chatTelemetry} /> : null}
                <form onSubmit={sendMessage} className="mt-2 flex flex-col gap-2 sm:flex-row">
                  <input
                    value={message}
                    onChange={(event) => setMessage(event.target.value)}
                    placeholder="Posez une question sur la réunion ou vos documents…"
                    className="min-w-0 flex-1 rounded border p-2 text-sm"
                  />
                  <button type="submit" disabled={busy} className="rounded bg-black px-3 py-2 text-sm text-white disabled:opacity-50">
                    Envoyer
                  </button>
                </form>
              </div>

              {current.assessment ? <AssessmentView assessment={current.assessment} /> : null}

              {current.summary ? (
                <div>
                  <h3 className="mb-1 text-sm font-medium">Compte rendu</h3>
                  <pre className="whitespace-pre-wrap break-words rounded bg-gray-50 p-3 text-sm">{current.summary}</pre>
                </div>
              ) : null}

              {(current.action_items?.length ?? 0) > 0 ? (
                <div>
                  <h3 className="mb-1 text-sm font-medium">Plan d’action</h3>
                  <ul className="list-disc pl-5 text-sm">
                    {current.action_items?.map((item) => <li key={item}>{item}</li>)}
                  </ul>
                </div>
              ) : null}
            </>
          ) : (
            <p className="text-sm text-gray-500">Démarrez une réunion ou sélectionnez-en une dans l’historique.</p>
          )}
        </section>
      </div>
    </main>
  );
};

export const Route = createFileRoute("/")({
  component: MeetingCoachPage,
});
