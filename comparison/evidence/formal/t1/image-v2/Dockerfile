FROM comparison-mlflow-codex:0.166.0
USER root
COPY bmad-uv /usr/local/bin/bmad-uv
RUN mv /usr/local/bin/uv /usr/local/bin/uv-native && mv /usr/local/bin/bmad-uv /usr/local/bin/uv && chmod 0755 /usr/local/bin/uv && printf '%s\n' 'export PATH=/opt/miniconda3/envs/testbed/bin:"$PATH"' > /etc/profile.d/mlflow-runtime.sh
USER pilot
