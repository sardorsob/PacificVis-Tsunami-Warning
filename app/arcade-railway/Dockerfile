FROM node:24.18.0-alpine@sha256:a0b9bf06e4e6193cf7a0f58816cc935ff8c2a908f81e6f1a95432d679c54fbfd
WORKDIR /atlas
COPY --chmod=0444 checksums.json server.mjs ./
COPY --chmod=0444 public/ ./public/
# Keep the flat asset directory traversable without making files executable.
RUN chmod 0555 public
USER node
ENV HOST=0.0.0.0
CMD ["node", "server.mjs"]
