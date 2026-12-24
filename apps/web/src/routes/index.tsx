import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import {
  getApiV1Meetings,
  getApiV1MeetingsMeetingId,
  postApiV1Meetings,
  postApiV1MeetingsMeetingIdChat,
  postApiV1MeetingsMeetingIdEnd,
} from "@/api/generated";
import type { MeetingResponse } from "@/api/generated";
import { unwrap } from "@/api/unwrap";
import { meetingAudioUrl, webSocketUrl } from "@/api/urls";

type Capture = {
  stop: () => Promise<Blob>;
};

const MeetingCoachPage = () => {
  const [meetings, setMeetings] = useState<MeetingResponse[]>([]);
  const [current, setCurrent] = useState<MeetingResponse | null>(null);
  const [title, setTitle] = useState("Réunion");
  const [transcript, setTranscript] = useState("");
  const [proactive, setProactive] = useState<string[]>([]);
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

  const openMeeting = async (meetingId: string) => {
    try {
      const meeting = await unwrap(
        getApiV1MeetingsMeetingId({ path: { meeting_id: meetingId }, throwOnError: true }),
      );
      setCurrent(meeting);
      setTranscript(meeting.transcript);
      setProactive([]);
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Ouverture impossible");
    }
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
      const data = JSON.parse(String(event.data)) as { type: string; text?: string; message?: string };
      if (data.type === "transcript" || data.type === "done") {
        setTranscript(data.text ?? "");
      } else if (data.type === "coach" && data.message) {
        setProactive((current) => [...current, data.message ?? ""]);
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
        socket.close();
        processor.disconnect();
        source.disconnect();
        stream.getTracks().forEach((track) => track.stop());
        await audioContext.close();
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
      const meeting = await unwrap(postApiV1Meetings({ body: { title }, throwOnError: true }));
      setCurrent(meeting);
      setTranscript("");
      setProactive([]);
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

  const sendMessage = async (event: FormEvent) => {
    event.preventDefault();
    if (!current || message.trim() === "") {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        postApiV1MeetingsMeetingIdChat({
          path: { meeting_id: current.id },
          body: { message },
          throwOnError: true,
        }),
      );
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
    <main className="mx-auto flex min-h-full max-w-6xl flex-col gap-6 p-6">
      <header>
        <h1 className="text-3xl font-semibold">Meeting Coach</h1>
        <p className="text-sm text-gray-600">Transcription live, coaching et compte rendu de réunion.</p>
        <p className="mt-2 text-sm text-gray-500">
          Teams/Meet : mode d’écoute planifié, non activé. Chaque participant doit consentir individuellement.
        </p>
      </header>

      {error ? <p className="rounded bg-red-50 p-3 text-sm text-red-700">{error}</p> : null}

      <div className="grid gap-6 md:grid-cols-[280px_1fr]">
        <section className="flex flex-col gap-4">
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

          <div>
            <h2 className="mb-2 text-sm font-medium">Réunions</h2>
            <ul className="flex flex-col gap-1">
              {meetings.map((meeting) => (
                <li key={meeting.id}>
                  <button
                    type="button"
                    onClick={() => openMeeting(meeting.id)}
                    className="w-full rounded border p-2 text-left text-sm hover:bg-gray-50"
                  >
                    <span className="font-medium">{meeting.title}</span>
                    <span className="ml-2 text-gray-500">{meeting.status}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="flex flex-col gap-4">
          {current ? (
            <>
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-xl font-semibold">{current.title}</h2>
                  <p className="text-sm text-gray-500">{current.status}</p>
                </div>
                <button
                  type="button"
                  onClick={endMeeting}
                  disabled={busy || current.status === "ended"}
                  className="rounded border px-3 py-2 text-sm disabled:opacity-50"
                >
                  {recording ? "Arrêter et générer le compte rendu" : "Générer le compte rendu"}
                </button>
              </div>

              {current.audio_available ? (
                <a href={meetingAudioUrl(current.id)} download className="text-sm text-blue-700 underline">
                  Télécharger l’enregistrement audio
                </a>
              ) : null}

              <div>
                <h3 className="mb-1 text-sm font-medium">Transcript live</h3>
                <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded bg-gray-50 p-3 text-sm">
                  {transcript || "L’audio transcrit apparaîtra ici."}
                </pre>
              </div>

              <div>
                <h3 className="mb-1 text-sm font-medium">Coach</h3>
                {proactive.length > 0 ? (
                  <div className="mb-2 flex flex-col gap-2 rounded bg-blue-50 p-3" aria-live="polite">
                    {proactive.map((hint, index) => (
                      <p key={`${index}-${hint}`} className="text-sm text-blue-900">
                        <span className="font-medium">Coach proactif : </span>
                        {hint}
                      </p>
                    ))}
                  </div>
                ) : null}
                <div className="flex max-h-56 flex-col gap-2 overflow-auto rounded border p-3">
                  {(current.messages ?? []).map((entry) => (
                    <p key={entry.id} className="text-sm">
                      <span className="font-medium">{entry.role === "user" ? "Vous" : "Coach"} : </span>
                      {entry.content}
                    </p>
                  ))}
                </div>
                <form onSubmit={sendMessage} className="mt-2 flex gap-2">
                  <input
                    value={message}
                    onChange={(event) => setMessage(event.target.value)}
                    placeholder="Posez une question sur la réunion ou sur un sujet…"
                    className="flex-1 rounded border p-2 text-sm"
                  />
                  <button type="submit" disabled={busy} className="rounded bg-black px-3 py-2 text-sm text-white disabled:opacity-50">
                    Envoyer
                  </button>
                </form>
              </div>

              {current.summary ? (
                <div>
                  <h3 className="mb-1 text-sm font-medium">Compte rendu</h3>
                  <pre className="whitespace-pre-wrap rounded bg-gray-50 p-3 text-sm">{current.summary}</pre>
                </div>
              ) : null}

              {(current.action_items?.length ?? 0) > 0 ? (
                <div>
                  <h3 className="mb-1 text-sm font-medium">Actions</h3>
                  <ul className="list-disc pl-5 text-sm">
                    {current.action_items?.map((item) => <li key={item}>{item}</li>)}
                  </ul>
                </div>
              ) : null}
            </>
          ) : (
            <p className="text-sm text-gray-500">Démarrez une réunion ou sélectionnez-en une.</p>
          )}
        </section>
      </div>
    </main>
  );
};

export const Route = createFileRoute("/")({
  component: MeetingCoachPage,
});
