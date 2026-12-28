"""Single native Kafka broker (KRaft mode, no Docker, no ZooKeeper) on localhost."""
import os
import shutil
import signal
import subprocess
import time

from confluent_kafka.admin import AdminClient, NewTopic

from ..common import ROOT

KAFKA, DATA, LOG = ROOT / ".tools/kafka", ROOT / "runtime/kafka", ROOT / "runtime/broker.log"
BOOTSTRAP = "localhost:19092"
ENV = {**os.environ, "JAVA_HOME": str(ROOT / ".tools/jre"), "KAFKA_HEAP_OPTS": "-Xmx512m -Xms256m", "LOG_DIR": str(ROOT / "runtime/kafka-logs")}
CONF = ROOT / "runtime/server.properties"


class Broker:
    def __init__(self, fresh=True):
        ROOT.joinpath("runtime").mkdir(exist_ok=True)
        if fresh:
            shutil.rmtree(DATA, ignore_errors=True)
            CONF.write_text(f"""process.roles=broker,controller
node.id=1
listeners=PLAINTEXT://localhost:19092,CONTROLLER://localhost:19093
advertised.listeners=PLAINTEXT://localhost:19092
controller.listener.names=CONTROLLER
controller.quorum.voters=1@localhost:19093
listener.security.protocol.map=PLAINTEXT:PLAINTEXT,CONTROLLER:PLAINTEXT
log.dirs={DATA}
offsets.topic.replication.factor=1
transaction.state.log.replication.factor=1
transaction.state.log.min.isr=1
group.initial.rebalance.delay.ms=0
auto.create.topics.enable=false
""")
            cid = subprocess.check_output([KAFKA / "bin/kafka-storage.sh", "random-uuid"], env=ENV, text=True).split()[-1]
            subprocess.run([KAFKA / "bin/kafka-storage.sh", "format", "-t", cid, "-c", CONF], env=ENV, check=True, stdout=subprocess.DEVNULL)
        self.start()

    def start(self):
        self.proc = subprocess.Popen([KAFKA / "bin/kafka-server-start.sh", CONF], env=ENV, stdout=LOG.open("a"),
                                     stderr=subprocess.STDOUT, start_new_session=True)
        end = time.time() + 60
        while time.time() < end:
            try:
                AdminClient({"bootstrap.servers": BOOTSTRAP, "log_level": 0}).list_topics(timeout=2)
                return
            except Exception:
                if self.proc.poll() is not None:
                    break
        raise RuntimeError(f"broker did not start, see {LOG}")

    def create_topic(self, name, partitions=3):
        admin = AdminClient({"bootstrap.servers": BOOTSTRAP})     # keep a reference: a collected client never answers
        admin.create_topics([NewTopic(name, partitions, 1)])[name].result(30)

    def kill(self):
        os.killpg(self.proc.pid, signal.SIGKILL)
        self.proc.wait()

    def stop(self):
        if self.proc.poll() is None:
            os.killpg(self.proc.pid, signal.SIGTERM)
            self.proc.wait(60)
