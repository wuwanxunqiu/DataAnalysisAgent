FROM python:3.11-slim-bookworm
RUN pip install --no-cache-dir pandas==2.2.3 matplotlib==3.10.1 seaborn==0.13.2 openpyxl==3.1.5 scikit-learn==1.6.1
ENV MPLBACKEND=Agg MPLCONFIGDIR=/tmp/matplotlib PYTHONIOENCODING=utf-8 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /work
COPY worker.py /opt/dataagent/worker.py
ENTRYPOINT ["python", "/opt/dataagent/worker.py"]
