FROM libercoders/featurebench-specs_pandas-instance_15f634a6@sha256:e484ae407255b4c2c481a842e476c3c3285d2032738adf0abd410fb5f776dab7 AS dependencies
FROM comparison-pilot-codex:0.166.0
COPY --from=dependencies /opt/miniconda3/envs/testbed /opt/miniconda3/envs/testbed
ENV PATH=/opt/miniconda3/envs/testbed/bin:$PATH
USER root
COPY bmad-uv /usr/local/bin/bmad-uv
RUN mv /usr/local/bin/uv /usr/local/bin/uv-native && mv /usr/local/bin/bmad-uv /usr/local/bin/uv && chmod 0755 /usr/local/bin/uv && printf '%s\n' 'export PATH=/opt/miniconda3/envs/testbed/bin:"$PATH"' > /etc/profile.d/pandas-runtime.sh
USER pilot
