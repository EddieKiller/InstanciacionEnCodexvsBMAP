FROM libercoders/featurebench-specs_astropy-instance_493bb78b@sha256:4b5e7489d8bee8e20b53f94c74833e6d9ee0163673ac4a36eecb0372ef01fda2 AS dependencies
FROM comparison-pilot-codex:0.166.0
COPY --from=dependencies /opt/miniconda3/envs/testbed /opt/miniconda3/envs/testbed
ENV PATH=/opt/miniconda3/envs/testbed/bin:$PATH
USER root
COPY bmad-uv /usr/local/bin/bmad-uv
RUN mv /usr/local/bin/uv /usr/local/bin/uv-native && mv /usr/local/bin/bmad-uv /usr/local/bin/uv && chmod 0755 /usr/local/bin/uv && printf '%s\n' 'export PATH=/opt/miniconda3/envs/testbed/bin:"$PATH"' > /etc/profile.d/astropy-runtime.sh
USER pilot
