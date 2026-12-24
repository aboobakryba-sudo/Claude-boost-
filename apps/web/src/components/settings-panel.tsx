import { useEffect, useState } from "react";

import {
  getApiV1Settings,
  postApiV1SettingsProvidersTest,
  putApiV1Settings,
} from "@/api/generated";
import type {
  ProviderSettings,
  ProviderTestResponse,
  SettingsPayload,
  SettingsStatus,
} from "@/api/generated";
import { unwrap } from "@/api/unwrap";
import { ProviderTelemetryView } from "./provider-telemetry";

const emptyProvider = (index: number): ProviderSettings => ({
  name: `provider-${index + 1}`,
  kind: "openai_compatible",
  base_url: "",
  model: "",
  api_key_env: "",
  enabled: true,
  cost_currency: "USD",
});

const optionalText = (value: string | null | undefined): string | null => value?.trim() || null;

export const SettingsPanel = ({
  status,
  onStatusChange,
}: {
  status: SettingsStatus | null;
  onStatusChange: (status: SettingsStatus) => void;
}) => {
  const [settings, setSettings] = useState<SettingsPayload | null>(null);
  const [testResult, setTestResult] = useState<ProviderTestResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!status?.can_manage_settings) {
      setSettings(null);
      return;
    }
    unwrap(getApiV1Settings({ throwOnError: true }))
      .then(setSettings)
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Paramètres indisponibles"));
  }, [status?.can_manage_settings]);

  const updateProvider = (index: number, patch: Partial<ProviderSettings>) => {
    setSettings((current) =>
      current
        ? {
            ...current,
            llm_providers: (current.llm_providers ?? []).map((provider, providerIndex) =>
              providerIndex === index ? { ...provider, ...patch } : provider,
            ),
          }
        : current,
    );
  };

  const save = async () => {
    if (!settings) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const body: SettingsPayload = {
        ...settings,
        llm_providers: (settings.llm_providers ?? []).map((provider) => ({
          ...provider,
          base_url: optionalText(provider.base_url),
          model: optionalText(provider.model),
          api_key_env: optionalText(provider.api_key_env),
        })),
      };
      const saved = await unwrap(putApiV1Settings({ body, throwOnError: true }));
      setSettings(saved);
      onStatusChange({ ...status!, demo_mode: saved.demo_mode ?? false });
      setTestResult(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Enregistrement impossible");
    } finally {
      setBusy(false);
    }
  };

  const validateProvider = async (provider: ProviderSettings, externalCall: boolean) => {
    if (externalCall && !window.confirm("Envoyer une requête à ce fournisseur peut entraîner des frais. Continuer ?")) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await unwrap(
        postApiV1SettingsProvidersTest({
          body: { provider, allow_external_call: externalCall },
          throwOnError: true,
        }),
      );
      setTestResult(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Test impossible");
    } finally {
      setBusy(false);
    }
  };

  if (!status) {
    return <p className="text-sm text-gray-500">Chargement des paramètres…</p>;
  }

  return (
    <details className="rounded border p-3">
      <summary className="cursor-pointer text-sm font-medium">Paramètres des fournisseurs</summary>
      <div className="mt-3 flex flex-col gap-3">
        {!status.can_manage_settings ? (
          <p className="text-xs text-gray-500">
            La modification est réservée aux identifiants listés dans <code>SETTINGS_ADMIN_USER_IDS</code>.
          </p>
        ) : settings ? (
          <>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={settings.demo_mode ?? false}
                onChange={(event) => setSettings({ ...settings, demo_mode: event.target.checked })}
              />
              Activer le mode démo synthétique
            </label>
            <label className="flex flex-col gap-1 text-sm">
              Transcription
              <select
                value={settings.transcription_provider ?? "voxtral"}
                onChange={(event) =>
                  setSettings({
                    ...settings,
                    transcription_provider: event.target.value as "voxtral" | "faster-whisper",
                  })
                }
                className="rounded border p-2"
              >
                <option value="voxtral">Voxtral (API serveur)</option>
                <option value="faster-whisper">faster-whisper (local, optionnel)</option>
              </select>
            </label>
            {settings.transcription_provider === "faster-whisper" ? (
              <div className="grid gap-2 sm:grid-cols-2">
                <input
                  aria-label="Modèle faster-whisper"
                  value={settings.faster_whisper_model ?? "base"}
                  onChange={(event) => setSettings({ ...settings, faster_whisper_model: event.target.value })}
                  className="rounded border p-2 text-sm"
                />
                <input
                  aria-label="Périphérique faster-whisper"
                  value={settings.faster_whisper_device ?? "cpu"}
                  onChange={(event) => setSettings({ ...settings, faster_whisper_device: event.target.value })}
                  className="rounded border p-2 text-sm"
                />
                <input
                  aria-label="Précision faster-whisper"
                  value={settings.faster_whisper_compute_type ?? "int8"}
                  onChange={(event) => setSettings({ ...settings, faster_whisper_compute_type: event.target.value })}
                  className="rounded border p-2 text-sm"
                />
                <input
                  aria-label="Dossier des modèles faster-whisper"
                  value={settings.faster_whisper_model_dir ?? ""}
                  onChange={(event) => setSettings({ ...settings, faster_whisper_model_dir: event.target.value })}
                  placeholder="Dossier de cache local (optionnel)"
                  className="rounded border p-2 text-sm"
                />
              </div>
            ) : null}

            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-medium">LLM ordonnés</h3>
              <button
                type="button"
                onClick={() =>
                  setSettings({
                    ...settings,
                    llm_providers: [...(settings.llm_providers ?? []), emptyProvider((settings.llm_providers?.length ?? 0))],
                  })
                }
                className="rounded border px-2 py-1 text-xs"
              >
                Ajouter
              </button>
            </div>
            {(settings.llm_providers ?? []).map((provider, index) => (
              <div key={index} className="flex flex-col gap-2 rounded bg-gray-50 p-2">
                <div className="flex items-center justify-between gap-2">
                  <input
                    aria-label={`Nom du provider ${index + 1}`}
                    value={provider.name}
                    onChange={(event) => updateProvider(index, { name: event.target.value })}
                    className="min-w-0 flex-1 rounded border p-2 text-sm"
                  />
                  <label className="flex items-center gap-1 text-xs">
                    <input
                      type="checkbox"
                      checked={provider.enabled ?? true}
                      onChange={(event) => updateProvider(index, { enabled: event.target.checked })}
                    />
                    Actif
                  </label>
                  <button
                    type="button"
                    onClick={() =>
                      setSettings({
                        ...settings,
                        llm_providers: (settings.llm_providers ?? []).filter((_, providerIndex) => providerIndex !== index),
                      })
                    }
                    className="text-xs text-red-700"
                  >
                    Retirer
                  </button>
                </div>
                <select
                  aria-label={`Type du provider ${index + 1}`}
                  value={provider.kind ?? "openai_compatible"}
                  onChange={(event) => updateProvider(index, { kind: event.target.value as "openai_compatible" | "mistral" })}
                  className="rounded border p-2 text-sm"
                >
                  <option value="openai_compatible">OpenAI-compatible / OmniRoute</option>
                  <option value="mistral">Mistral</option>
                </select>
                {provider.kind !== "mistral" ? (
                  <>
                    <input
                      aria-label={`URL du provider ${index + 1}`}
                      value={provider.base_url ?? ""}
                      onChange={(event) => updateProvider(index, { base_url: event.target.value })}
                      placeholder="https://hôte/v1"
                      className="rounded border p-2 text-sm"
                    />
                    <input
                      aria-label={`Modèle du provider ${index + 1}`}
                      value={provider.model ?? ""}
                      onChange={(event) => updateProvider(index, { model: event.target.value })}
                      placeholder="provider/model"
                      className="rounded border p-2 text-sm"
                    />
                    <input
                      aria-label={`Variable secrète du provider ${index + 1}`}
                      value={provider.api_key_env ?? ""}
                      onChange={(event) => updateProvider(index, { api_key_env: event.target.value })}
                      placeholder="OMNIROUTE_API_KEY (nom seulement)"
                      className="rounded border p-2 text-sm"
                    />
                  </>
                ) : null}
                <div className="grid grid-cols-3 gap-2">
                  <input
                    aria-label={`Coût entrée ${index + 1}`}
                    type="number"
                    min="0"
                    step="any"
                    value={provider.input_cost_per_million ?? ""}
                    onChange={(event) =>
                      updateProvider(index, {
                        input_cost_per_million: event.target.value === "" ? null : Number(event.target.value),
                      })
                    }
                    placeholder="Prix entrée / 1M"
                    className="rounded border p-2 text-sm"
                  />
                  <input
                    aria-label={`Coût sortie ${index + 1}`}
                    type="number"
                    min="0"
                    step="any"
                    value={provider.output_cost_per_million ?? ""}
                    onChange={(event) =>
                      updateProvider(index, {
                        output_cost_per_million: event.target.value === "" ? null : Number(event.target.value),
                      })
                    }
                    placeholder="Prix sortie / 1M"
                    className="rounded border p-2 text-sm"
                  />
                  <input
                    aria-label={`Devise du provider ${index + 1}`}
                    value={provider.cost_currency ?? "USD"}
                    onChange={(event) => updateProvider(index, { cost_currency: event.target.value.toUpperCase() })}
                    maxLength={3}
                    className="rounded border p-2 text-sm"
                  />
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void validateProvider(provider, false)}
                    className="rounded border px-2 py-1 text-xs disabled:opacity-50"
                  >
                    Valider la configuration
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void validateProvider(provider, true)}
                    className="rounded border px-2 py-1 text-xs disabled:opacity-50"
                  >
                    Tester avec appel externe
                  </button>
                </div>
              </div>
            ))}
            <p className="text-xs text-gray-500">
              Les clés ne sont jamais demandées dans le navigateur. Seuls les noms des variables serveur sont stockés.
            </p>
            <button
              type="button"
              disabled={busy}
              onClick={() => void save()}
              className="rounded bg-black px-3 py-2 text-sm text-white disabled:opacity-50"
            >
              {busy ? "Traitement…" : "Enregistrer les paramètres"}
            </button>
          </>
        ) : (
          <p className="text-sm text-gray-500">Paramètres indisponibles.</p>
        )}
        {error ? <p className="text-sm text-red-700">{error}</p> : null}
        {testResult ? (
          <div className="rounded bg-gray-50 p-2">
            <p className="text-sm">{testResult.external_call ? "Appel externe réussi" : "Configuration valide"}</p>
            <ProviderTelemetryView
              telemetry={{
                provider: testResult.provider,
                upstream_provider: testResult.upstream_provider,
                latency_ms: testResult.latency_ms,
                cost_amount: testResult.cost_amount,
                cost_currency: testResult.cost_currency,
                cost_note: testResult.cost_note,
                fallback: false,
              }}
            />
          </div>
        ) : null}
      </div>
    </details>
  );
};
