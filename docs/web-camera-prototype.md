# Protótipo de câmera Web

## Executar

```bash
.venv/bin/python -m streamlit run app/camera_permission.py
```

Abra em `https://...` ou `http://localhost:8501`. Câmera acessível exige contexto seguro. O Streamlit serve o componente, mas os frames, landmarks, métricas e modelo MediaPipe permanecem no navegador.

## Exportação

Clique em **Exportar amostras** para baixar um JSON com:

- `format: ai-fitness-coach-pose-diagnostic-v1`
- metadados do navegador e da câmera
- métricas efetivas de FPS, latência de inferência e perda aproximada
- timestamps relativos em milissegundos
- 33 landmarks normalizados (`x`, `y`, `z`, `visibility`, `presence`)
- landmarks 3D do mundo, quando disponíveis

A exportação não contém vídeo nem imagens de frame.

## Esquema diagnóstico

Cada amostra usa `landmarkSchema: mediapipe-pose-33-v1`. Esse identificador permite alinhar o índice e o significado dos 33 pontos com a extração Python antes da integração. O contrato definitivo exige revisão conjunta com Rafael/Emanuel.

A contagem, geometria científica e classificação não são implementadas neste protótipo.

## Métricas

- FPS efetivo: quantidade de callbacks processados por segundo.
- Latência média: tempo exclusivo de `detectForVideo` no navegador.
- Perda aproximada: estimada por intervalos maiores que 66 ms entre callbacks, quando o navegador fornece `requestVideoFrameCallback` ou um fallback de `requestAnimationFrame`.
- Uso de recursos: exporta memória do dispositivo quando disponível (`navigator.deviceMemory`) e concorrência do hardware. APIs de memória por processo não são padronizadas e não são enviadas ao servidor.

A execução real deve ser registrada manualmente em cada navegador testado. Até validar, não inventar valores de FPS, latência ou suporte móvel.
