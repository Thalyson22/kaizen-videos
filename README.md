# kaizen-videos

Converte as animações dos exercícios do Kaizen para 1080×1080 a 60 quadros por segundo e envia para o Cloudflare R2.

- A lista de vídeos fica criptografada em `jobs.enc`; a chave fica só no bucket privado.
- As chaves ficam nos segredos do repositório (`R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`).
- Para rodar de novo: altere `run.txt` ou use "Run workflow" na aba Actions. Vídeos já enviados são pulados.
