import { useEffect, useRef, useState } from "react";

import type { MeetingResponse } from "@/api/generated";
import type { ProactiveSuggestion } from "./proactive-coaching";
import { ProviderTelemetryView } from "./provider-telemetry";

const demoMeeting = (): MeetingResponse => {
  const now = new Date().toISOString();
  return {
    id: "00000000-0000-0000-0000-000000000001",
    title: "Démo QHSE — données synthétiques",
    coaching_profile: "qhse",
    recording_consent: true,
    status: "ended",
    transcript:
      "Nous devons analyser le risque avant de valider la procédure. Je propose une action avec un responsable et une échéance.",
    summary:
      "### Faits établis\nAucun fait extérieur vérifié.\n\n### Exigences réglementaires\nAucune exigence vérifiée sans source.\n\n### Hypothèses\nLa procédure doit être confirmée.\n\n### Recommandations\nFaire valider le risque par un responsable QHSE.",
    action_items: ["Faire valider la procédure par un responsable QHSE"],
    assessment: {
      facts: ["Aucun fait extérieur vérifié."],
      requirements: ["Aucune exigence vérifiée sans source."],
      hypotheses: ["La procédure doit être confirmée."],
      recommendations: ["Faire valider le risque par un responsable QHSE."],
    },
    audio_available: false,
    messages: [
      {
        id: "demo-message-1",
        role: "assistant",
        content: "Suggestion de démo : confirmez le responsable, l’échéance et la preuve attendue.",
        created_at: now,
      },
    ],
    created_at: now,
    ended_at: now,
  };
};

const demoSuggestions = (): ProactiveSuggestion[] => [
  {
    kind: "action",
    text: "Confirmez le responsable, l’échéance et la preuve attendue.",
    source: "démo locale",
    fallback: true,
    latency_ms: 0,
    cost_amount: 0,
    cost_currency: "EUR",
    cost_note: "données synthétiques — aucun appel API",
  },
];

const MicrophoneTest = () => {
  const streamRef = useRef<MediaStream | null>(null);
  const contextRef = useRef<AudioContext | null>(null);
  const frameRef = useRef<number | null>(null);
  const [active, setActive] = useState(false);
  const [level, setLevel] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const stop = () => {
    if (frameRef.current !== null) {
      cancelAnimationFrame(frameRef.current);
      frameRef.current = null;
    }
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (contextRef.current) {
      void contextRef.current.close();
      contextRef.current = null;
    }
    setActive(false);
    setLevel(0);
  };

  useEffect(
    () => () => {
      if (frameRef.current !== null) {
        cancelAnimationFrame(frameRef.current);
      }
      streamRef.current?.getTracks().forEach((track) => track.stop());
      if (contextRef.current) {
        void contextRef.current.close();
      }
    },
    [],
  );

  const start = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const context = new AudioContext();
      const source = context.createMediaStreamSource(stream);
      const analyser = context.createAnalyser();
      analyser.fftSize = 256;
      source.connect(analyser);
      streamRef.current = stream;
      contextRef.current = context;
      const samples = new Uint8Array(analyser.fftSize);
      const update = () => {
        analyser.getByteTimeDomainData(samples);
        const rms = Math.sqrt(samples.reduce((sum, sample) => sum + ((sample - 128) / 128) ** 2, 0) / samples.length);
        setLevel(Math.min(1, rms * 4));
        frameRef.current = requestAnimationFrame(update);
      };
      update();
      setActive(true);
    } catch {
      setError("Micro inaccessible ou autorisation refusée.");
    }
  };

  return (
    <div className="rounded bg-gray-50 p-3">
      <h3 className="text-sm font-medium">Test du microphone local</h3>
      <p className="mt-1 text-xs text-gray-500">
        Teste l’accès au micro sans enregistrement, transcription ni envoi vers une API.
      </p>
      <div className="mt-2 flex items-center gap-3">
        <button
          type="button"
          onClick={() => (active ? stop() : void start())}
          className="rounded border px-3 py-2 text-sm"
        >
          {active ? "Arrêter le test micro" : "Tester le micro"}
        </button>
        {active ? <span className="text-xs">Niveau : {Math.round(level * 100)} %</span> : null}
      </div>
      {active ? <p className="mt-2 text-xs text-green-700">Micro local accessible ; aucun audio envoyé.</p> : null}
      {error ? <p className="mt-2 text-sm text-red-700">{error}</p> : null}
    </div>
  );
};

export const DemoPanel = ({
  demoMode,
  onLoadDemo,
}: {
  demoMode: boolean;
  onLoadDemo: (meeting: MeetingResponse, suggestions: ProactiveSuggestion[]) => void;
}) => {
  if (!demoMode) {
    return null;
  }
  return (
    <section className="rounded border border-amber-200 bg-amber-50 p-3" aria-label="Mode démo privé">
      <h2 className="text-sm font-medium">Mode démo privé · données synthétiques</h2>
      <p className="mt-1 text-xs text-amber-900">
        Découvrez les fonctionnalités sans configurer d’API. Aucun élément de cette démo n’est une réunion réelle.
      </p>
      <div className="mt-3 flex flex-col gap-3">
        <button
          type="button"
          onClick={() => onLoadDemo(demoMeeting(), demoSuggestions())}
          className="rounded bg-black px-3 py-2 text-sm text-white"
        >
          Charger la réunion de démonstration
        </button>
        <MicrophoneTest />
        <ProviderTelemetryView
          telemetry={{
            provider: "démo locale",
            latency_ms: 0,
            cost_amount: 0,
            cost_currency: "EUR",
            cost_note: "aucun appel API · données synthétiques",
            fallback: true,
          }}
        />
      </div>
    </section>
  );
};
