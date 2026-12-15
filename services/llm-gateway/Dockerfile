FROM ghcr.io/berriai/litellm:main-stable

WORKDIR /app
COPY generate_config.py entrypoint.sh /app/
RUN chmod +x /app/entrypoint.sh

EXPOSE 4000

HEALTHCHECK --interval=20s --timeout=5s --start-period=40s --retries=10 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:4000/health/liveliness')"

ENTRYPOINT ["/app/entrypoint.sh"]
