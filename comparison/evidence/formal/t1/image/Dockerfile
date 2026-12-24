FROM libercoders/featurebench-specs_mlflow-instance_efffa87e@sha256:5a63b594bc99a6dcd876289974979606b276edd49e966020111db3590c40add4 AS dependencies
FROM comparison-pilot-codex:0.166.0
COPY --from=dependencies /opt/miniconda3/envs/testbed /opt/miniconda3/envs/testbed
ENV PATH=/opt/miniconda3/envs/testbed/bin:$PATH
