import { useId, useState, type DragEvent } from "react";
import { Upload } from "lucide-react";
import { MAX_VIDEO_MIB, MAX_VIDEO_SECONDS } from "@/hooks/analysisState";

interface VideoDropzoneProps {
  onFile: (file: File) => void;
  onReject: (message: string) => void;
  disabled?: boolean;
}

/** Área de soltar que também é um campo de arquivo comum, acessível por teclado. */
export function VideoDropzone({ onFile, onReject, disabled = false }: VideoDropzoneProps) {
  const inputId = useId();
  const hintId = useId();
  const [dragging, setDragging] = useState(false);

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragging(false);
    if (disabled) return;
    const files = event.dataTransfer.files;
    if (files.length > 1) onReject("Solte um vídeo por vez.");
    else if (files.length === 1) onFile(files[0]);
  }

  return (
    <label
      htmlFor={inputId}
      className="dropzone"
      data-dragging={dragging || undefined}
      data-disabled={disabled || undefined}
      onDragOver={(event) => {
        event.preventDefault();
        if (!disabled) setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
    >
      <input
        id={inputId}
        className="sr-only"
        type="file"
        accept="video/mp4,.mp4"
        disabled={disabled}
        aria-describedby={hintId}
        onChange={(event) => {
          const file = event.currentTarget.files?.[0];
          // Limpa o campo para que escolher o mesmo arquivo de novo dispare a troca.
          event.currentTarget.value = "";
          if (file) onFile(file);
        }}
      />
      <span className="dropzone__icon" aria-hidden="true"><Upload /></span>
      <span className="dropzone__title">Arraste o vídeo para cá</span>
      <span className="dropzone__action">ou escolha um arquivo</span>
      <span className="dropzone__hint" id={hintId}>
        MP4 de até {MAX_VIDEO_MIB} MiB e {MAX_VIDEO_SECONDS} segundos
      </span>
    </label>
  );
}
