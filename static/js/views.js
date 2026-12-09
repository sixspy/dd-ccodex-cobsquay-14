/* global Vue */
(function () {
  const { defineComponent } = Vue;

  const LoginView = defineComponent({
    name: "LoginView",
    props: ["api"],
    emits: ["login", "toast"],
    data() {
      return {
        username: "quay01",
        password: "quay01",
        loading: false,
        health: null,
      };
    },
    mounted() {
      this.api.health().then((h) => (this.health = h)).catch(() => {});
    },
    methods: {
      async submit() {
        this.loading = true;
        try {
          const user = await this.api.login(this.username, this.password);
          this.$emit("login", user);
        } catch (e) {
          this.$emit("toast", e.message || "登录失败");
        } finally {
          this.loading = false;
        }
      },
    },
    template: `
    <section class="panel login-panel">
      <h1>码头值班登录</h1>
      <p class="muted">账号 quay01 / quay01 · COBS/SLIP 填充帧遥测</p>
      <form class="form-grid" @submit.prevent="submit">
        <label>值班账号<input v-model="username" autocomplete="username" /></label>
        <label>口令<input v-model="password" type="password" autocomplete="current-password" /></label>
        <button class="primary" :disabled="loading">{{ loading ? '校验中…' : '进入控制台' }}</button>
      </form>
      <p class="footnote" v-if="health">服务状态 {{ health.status }} · 库 {{ health.db }}</p>
    </section>`,
  });

  const FeedView = defineComponent({
    name: "FeedView",
    props: ["api"],
    emits: ["toast"],
    data() {
      return {
        berths: [],
        feeds: [],
        kit: null,
        form: { berth_id: 2, hoist_label: "HOIST-A2-14", payload: "QY-BPS-OVER-14|甲二泊位|吊具报文洪峰|序列014" },
        lastResult: null,
      };
    },
    watch: {
      "form.berth_id"() {
        this.loadKit();
      },
    },
    async mounted() {
      await this.refresh();
      await this.loadKit();
    },
    methods: {
      async loadKit() {
        try {
          const res = await this.api.lineKit(Number(this.form.berth_id));
          this.kit = res.kit || null;
        } catch (e) {
          this.kit = null;
        }
      },
      kitText() {
        const k = this.kit;
        if (!k) return "齐套灯态加载中";
        if (k.kit_green) return "齐套绿灯亮 · 线速在预算线内，可走升册交割";
        if (k.verdict === "over_budget") return "齐套灯灭 · 线速越预算线 +" + k.over_percent + "%，本班禁止交割";
        return "齐套灯灭 · 该泊位暂无有效线速读数";
      },
      async refresh() {
        try {
          const b = await this.api.berths();
          this.berths = b.items || [];
          if (this.berths.length && !this.form.berth_id) {
            this.form.berth_id = this.berths[0].id;
          }
          const f = await this.api.feeds();
          this.feeds = f.items || [];
        } catch (e) {
          this.$emit("toast", e.message);
        }
      },
      async submitFeed() {
        try {
          const res = await this.api.feed({
            berth_id: Number(this.form.berth_id),
            hoist_label: this.form.hoist_label,
            payload: this.form.payload,
          });
          this.lastResult = res;
          this.$emit("toast", res.ok ? "投喂成功，已生成 SLIP 帧" : "投喂失败");
          await this.refresh();
        } catch (e) {
          this.$emit("toast", e.message);
        }
      },
    },
    computed: {
      helpHtml() {
        return window.CobsquayHelp ? window.CobsquayHelp.renderHelp("feed") : "";
      },
    },
    template: `
    <section class="split">
      <div class="panel">
        <h2>吊次遥测投喂</h2>
        <p class="muted">明文载荷经 COBS 再 SLIP 封帧，供沙箱试解与正式升册。</p>
        <div :class="['kit-banner', kit && kit.kit_green ? 'kit-banner-green' : 'kit-banner-red']"
             data-testid="feed-kit-banner" :data-kit-green="kit && kit.kit_green ? 'true' : 'false'">
          <span :class="['lamp-dot', kit && kit.kit_green ? 'lamp-on' : (kit && kit.verdict === 'over_budget' ? 'lamp-off-over' : 'lamp-off-unknown')]"
                data-testid="feed-kit-lamp" role="img" :aria-label="kitText()"></span>
          <div class="kit-banner-text">
            <strong data-testid="feed-kit-text">{{ kitText() }}</strong>
            <p class="muted small" v-if="kit && kit.bps != null">
              {{ kit.berth_code }} 最新读数 {{ kit.bps }} / 预算 {{ kit.budget_bps }} bps
              <template v-if="kit.sample_ref"> · 样本 {{ kit.sample_ref }}</template>
              <template v-else-if="kit.sample_id != null"> · 样本 #{{ kit.sample_id }}</template>
              （灯态与线速稳定板、正式吊次册同源）
            </p>
          </div>
        </div>
        <form class="form-grid" @submit.prevent="submitFeed">
          <label>泊位
            <select v-model="form.berth_id">
              <option v-for="b in berths" :key="b.id" :value="b.id">{{ b.code }} · {{ b.name }}</option>
            </select>
          </label>
          <label>吊具标号<input v-model="form.hoist_label" /></label>
          <label>载荷文本<textarea v-model="form.payload" rows="4"></textarea></label>
          <button class="primary">生成填充帧并入库</button>
        </form>
        <div v-if="lastResult && lastResult.ok" class="result-card">
          <h3>最近帧摘要</h3>
          <p>feed #{{ lastResult.feed_id }} · 长 {{ lastResult.stuffed_len }} 字节</p>
          <pre class="hex">{{ lastResult.stuffed_hex }}</pre>
        </div>
        <div v-html="helpHtml"></div>
      </div>
      <div class="panel table-panel">
        <h3>近期投喂</h3>
        <table>
          <thead><tr><th>ID</th><th>泊位</th><th>吊具</th><th>预览</th><th>时间</th></tr></thead>
          <tbody>
            <tr v-for="row in feeds" :key="row.id">
              <td>{{ row.id }}</td><td>{{ row.berth_code }}</td><td>{{ row.hoist_label }}</td>
              <td class="mono">{{ row.payload_preview }}</td><td>{{ row.created_at }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>`,
  });

  const SandboxView = defineComponent({
    name: "SandboxView",
    props: ["api"],
    emits: ["toast"],
    data() {
      return {
        feeds: [],
        frameHex: "",
        feedId: null,
        result: null,
        cuts: [],
      };
    },
    async mounted() {
      try {
        const f = await this.api.feeds();
        this.feeds = f.items || [];
        if (this.feeds[0]) {
          this.feedId = this.feeds[0].id;
          this.frameHex = this.feeds[0].stuffed_hex;
        }
        const c = await this.api.cuts();
        this.cuts = c.items || [];
      } catch (e) {
        this.$emit("toast", e.message);
      }
    },
    methods: {
      pickFeed(id) {
        const row = this.feeds.find((x) => x.id === id);
        if (row) this.frameHex = row.stuffed_hex;
      },
      async runDecode() {
        try {
          this.result = await this.api.sandbox({ frame_hex: this.frameHex, feed_id: this.feedId });
          this.$emit("toast", this.result.decode_ok ? "沙箱试解通过" : "试解失败，见详情");
        } catch (e) {
          this.$emit("toast", e.message);
        }
      },
      async probeCut(id) {
        try {
          const r = await this.api.cutProbe(id, { frame_hex: this.frameHex });
          this.$emit("toast", "刀" + id + " → " + r.status);
        } catch (e) {
          this.$emit("toast", e.message);
        }
      },
    },
    template: `
    <section class="panel">
      <h2>填充帧沙箱</h2>
      <p class="muted">在此试解 SLIP+COBS，不写正式吊次册；十五刀探测返回 pending。</p>
      <div class="sandbox-grid">
        <label>关联投喂
          <select v-model="feedId" @change="pickFeed(Number(feedId))">
            <option v-for="f in feeds" :key="f.id" :value="f.id">#{{ f.id }} {{ f.hoist_label }}</option>
          </select>
        </label>
        <label>帧十六进制<textarea v-model="frameHex" rows="6" class="mono"></textarea></label>
        <button class="primary" @click="runDecode">试解帧</button>
      </div>
      <div v-if="result" class="result-card" :class="{ ok: result.decode_ok, bad: !result.decode_ok }">
        <h3>试解结果</h3>
        <p>通过：{{ result.decode_ok ? '是' : '否' }}</p>
        <p v-if="result.slip_error">SLIP：{{ result.slip_error }}</p>
        <p v-if="result.cobs_error">COBS：{{ result.cobs_error }}</p>
        <p v-if="result.roundtrip">往返载荷 {{ result.roundtrip.payload_hex }}</p>
      </div>
      <div class="cuts-grid">
        <button v-for="c in cuts" :key="c.cut_id" class="ghost" @click="probeCut(c.cut_id)">
          刀{{ c.cut_id }} {{ c.title }}
        </button>
      </div>
    </section>`,
  });

  const FormalView = defineComponent({
    name: "FormalView",
    props: ["api"],
    emits: ["toast"],
    data() {
      return {
        items: [],
        berths: [],
        gateBerthId: 2,
        kit: null,
        feedId: "",
        versionId: 1,
        lastCommit: null,
        committing: false,
      };
    },
    watch: {
      gateBerthId() {
        this.loadKit();
      },
    },
    async mounted() {
      try {
        const b = await this.api.berths();
        this.berths = b.items || [];
      } catch (e) {
        /* ignore */
      }
      await this.load();
      await this.loadKit();
    },
    methods: {
      async load() {
        try {
          const res = await this.api.formalList();
          this.items = res.items || [];
        } catch (e) {
          this.$emit("toast", e.message);
        }
      },
      async loadKit() {
        if (!this.gateBerthId) {
          this.kit = null;
          return;
        }
        try {
          const res = await this.api.lineKit(Number(this.gateBerthId));
          this.kit = res.kit || null;
        } catch (e) {
          this.kit = null;
        }
      },
      commitMessage(res) {
        const map = {
          line_budget_over: "线速预算越阈：齐套绿灯已灭，本册拒收这一班交割，并已登记拒帧廊",
          frame_decode_fail: "帧往返解码失败，已转入拒帧廊，禁止升册",
          version_unregistered: "帧版本未登记，禁止升册",
          unknown_feed: "投喂 ID 不存在",
        };
        return map[res.error] || res.error || "升册失败";
      },
      kitText() {
        const k = this.kit;
        if (!k) return "闸门灯态加载中";
        if (k.kit_green) return "闸门齐套绿灯亮：线速在预算线内，允许确认升册";
        if (k.verdict === "over_budget") return "闸门齐套灯灭：线速越预算线，任何升册交割一律拒收";
        return "闸门齐套灯灭：该泊位暂无有效线速读数";
      },
      async commit() {
        if (this.committing) return;
        this.committing = true;
        this.lastCommit = null;
        try {
          const res = await this.api.formalCommit({
            feed_id: Number(this.feedId),
            frame_version_id: Number(this.versionId),
          });
          this.lastCommit = res;
          if (res.ok) {
            this.$emit("toast", "已写入正式册 序" + res.sequence_no);
          } else {
            this.$emit("toast", this.commitMessage(res));
          }
          await this.load();
          await this.loadKit();
        } catch (e) {
          this.$emit("toast", e.message);
        } finally {
          this.committing = false;
        }
      },
    },
    template: `
    <section class="panel" data-testid="formal-page">
      <h2>正式吊次册</h2>
      <p class="muted">仅 decode 通过且版本已登记之投喂可升册。刀14 甲路径：泊位线速越出预算线时齐套灯灭，本册拒绝收下本班交割，拒收帧进入拒帧廊。</p>
      <div :class="['kit-banner', kit && kit.kit_green ? 'kit-banner-green' : 'kit-banner-red']"
           data-testid="formal-kit-banner" :data-kit-green="kit && kit.kit_green ? 'true' : 'false'">
        <span :class="['lamp-dot', kit && kit.kit_green ? 'lamp-on' : (kit && kit.verdict === 'over_budget' ? 'lamp-off-over' : 'lamp-off-unknown')]"
              data-testid="formal-kit-lamp" role="img" :aria-label="kitText()"></span>
        <div class="kit-banner-text">
          <strong data-testid="formal-kit-text">{{ kitText() }}</strong>
          <p class="muted small" v-if="kit && kit.bps != null">
            {{ kit.berth_code }} 最新 {{ kit.bps }} / 预算 {{ kit.budget_bps }} bps
            <template v-if="kit.over_percent != null && kit.verdict === 'over_budget'"> · 越阈 +{{ kit.over_percent }}%</template>
            <template v-if="kit.sample_ref"> · 样本 {{ kit.sample_ref }}</template>
          </p>
        </div>
        <label class="gate-berth-select">闸门泊位
          <select v-model="gateBerthId" data-testid="formal-gate-berth">
            <option v-for="b in berths" :key="b.id" :value="b.id">{{ b.code }} · {{ b.name }}</option>
          </select>
        </label>
      </div>
      <div class="inline-form">
        <label>投喂 ID<input v-model="feedId" placeholder="如 103" data-testid="formal-feed-id" /></label>
        <label>帧版本<input v-model="versionId" type="number" min="1" data-testid="formal-version" /></label>
        <button class="primary" :disabled="committing" data-testid="formal-commit" @click="commit">{{ committing ? '提交中…' : '确认升册' }}</button>
        <button class="ghost" @click="load">刷新</button>
      </div>
      <div v-if="lastCommit" class="result-card" :class="lastCommit.ok ? 'ok' : 'bad'"
           data-testid="formal-commit-result" :data-ok="lastCommit.ok ? 'true' : 'false'">
        <h3>{{ lastCommit.ok ? '交割已入账' : '交割被闸门拒收' }}</h3>
        <p v-if="lastCommit.ok">正式册序号 <strong>{{ lastCommit.sequence_no }}</strong> · 版本 {{ lastCommit.version }}
          · 提交时闸门裁决 {{ lastCommit.kit ? lastCommit.kit.verdict : '未知' }}</p>
        <template v-else>
          <p><strong>{{ commitMessage(lastCommit) }}</strong></p>
          <p class="mono small" v-if="lastCommit.reason_text" data-testid="formal-reject-reason">{{ lastCommit.reason_text }}</p>
        </template>
      </div>
      <table>
        <thead><tr><th>序</th><th>泊位</th><th>吊具</th><th>版本</th><th>载荷</th><th>时间</th></tr></thead>
        <tbody>
          <tr v-for="row in items" :key="row.id" data-testid="formal-row">
            <td>{{ row.sequence_no }}</td>
            <td>{{ row.berth_code }}</td>
            <td>{{ row.hoist_label }}</td>
            <td>{{ row.version_label }}</td>
            <td class="mono">{{ row.payload_hex }}</td>
            <td>{{ row.committed_at }}</td>
          </tr>
          <tr v-if="!items.length"><td colspan="6" class="muted">正式吊次册暂无入账记录</td></tr>
        </tbody>
      </table>
    </section>`,
  });

  const RefuseView = defineComponent({
    name: "RefuseView",
    props: ["api"],
    emits: ["toast"],
    data() {
      return { items: [], summary: {}, probeHex: "c0c0" };
    },
    async mounted() {
      await this.reload();
    },
    methods: {
      async reload() {
        try {
          const res = await this.api.refuseList();
          this.items = res.items || [];
          this.summary = res.summary || {};
        } catch (e) {
          this.$emit("toast", e.message);
        }
      },
      async probe() {
        try {
          await this.api.refuseProbe({ frame_hex: this.probeHex, source: "ui" });
          this.$emit("toast", "已探测帧");
          await this.reload();
        } catch (e) {
          this.$emit("toast", e.message);
        }
      },
    },
    template: `
    <section class="panel">
      <h2>拒帧廊</h2>
      <p class="muted">展示被拒帧与原因，禁止与正式册混读假绿。</p>
      <p>累计 {{ summary.total || 0 }} 条</p>
      <div class="inline-form">
        <input v-model="probeHex" class="mono wide" />
        <button @click="probe">探测并登记</button>
      </div>
      <table>
        <thead><tr><th>来源</th><th>原因</th><th>说明</th><th>帧</th></tr></thead>
        <tbody>
          <tr v-for="row in items" :key="row.id" data-testid="refuse-row" :data-reason-code="row.reason_code">
            <td>{{ row.source }}</td>
            <td><span class="pill bad" :data-testid="'refuse-status-' + row.id">{{ row.display_status }}</span></td>
            <td>{{ row.reason_text }}</td>
            <td class="mono small">{{ row.frame_hex }}</td>
          </tr>
          <tr v-if="!items.length"><td colspan="4" class="muted">拒帧廊暂无记录</td></tr>
        </tbody>
      </table>
    </section>`,
  });

  const LinePerfView = defineComponent({
    name: "LinePerfView",
    props: ["api"],
    emits: ["toast"],
    data() {
      return {
        board: { samples: [], aggregate: {}, kit_lamps: [] },
        lamps: [],
        form: { berth_id: 2, bps: 156800, budget_bps: 128000, sample_ref: "QY-BPS-OVER-14" },
        berths: [],
        submitting: false,
      };
    },
    async mounted() {
      try {
        const b = await this.api.berths();
        this.berths = b.items || [];
      } catch (e) {
        /* ignore */
      }
      await this.refresh();
    },
    computed: {
      selectedLamp() {
        const id = Number(this.form.berth_id);
        return this.lamps.find((l) => Number(l.berth_id) === id) || null;
      },
      helpHtml() {
        return window.CobsquayHelp ? window.CobsquayHelp.renderHelp("lineperf") : "";
      },
    },
    methods: {
      async refresh() {
        try {
          this.board = await this.api.lineBoard();
          this.lamps = this.board.kit_lamps || [];
        } catch (e) {
          this.$emit("toast", e.message);
        }
      },
      lampText(lamp) {
        if (!lamp) return "灯态加载中";
        if (lamp.kit_green) return "齐套绿灯亮 · 线速在预算线内";
        if (lamp.verdict === "over_budget") {
          return "齐套灯灭 · 越阈 +" + lamp.over_percent + "% · 禁止交割";
        }
        return "齐套灯灭 · 暂无有效读数";
      },
      async sample() {
        if (this.submitting) return;
        this.submitting = true;
        try {
          const res = await this.api.lineSample({
            berth_id: Number(this.form.berth_id),
            bps: Number(this.form.bps),
            budget_bps: Number(this.form.budget_bps),
            sample_ref: this.form.sample_ref || null,
          });
          this.$emit(
            "toast",
            "已记录样本 " + (res.sample_ref || ("#" + res.id)) +
              "：" + (res.kit_green ? "齐套绿灯亮" : "线速越线，齐套灯熄灭")
          );
          await this.refresh();
        } catch (e) {
          this.$emit("toast", e.message);
        } finally {
          this.submitting = false;
        }
      },
    },
    template: `
    <section class="panel" data-testid="lineperf-page">
      <h2>线速稳定板</h2>
      <p class="muted">对比预算线速与实测，越阈不得标齐套绿。</p>
      <p class="path-rule"><span class="path-badge">当班选定 · 甲路径</span>
        线速一越出预算线，齐套绿灯立即熄灭，正式吊次册拒收本班交割；不启用乙路径的回线单次点亮。</p>
      <div class="stats">
        <div class="stat">均值 {{ Number(board.aggregate.avg_bps || 0).toFixed(0) }} bps</div>
        <div class="stat">峰值 {{ Number(board.aggregate.peak_bps || 0).toFixed(0) }} bps</div>
        <div class="stat">越阈次数 {{ board.aggregate.over_count || 0 }}</div>
      </div>

      <h3 class="lamp-title">齐套灯总览（与线速板 / 正式吊次册同源）</h3>
      <div class="kit-strip" data-testid="kit-strip" aria-label="各泊位齐套灯状态">
        <div v-for="lamp in lamps" :key="lamp.berth_id"
             :data-testid="'kit-lamp-card-' + lamp.berth_id"
             :data-verdict="lamp.verdict" :data-kit-green="lamp.kit_green ? 'true' : 'false'"
             :class="['kit-card', lamp.kit_green ? 'kit-green' : (lamp.verdict === 'over_budget' ? 'kit-red' : 'kit-grey')]">
          <span :class="['lamp-dot', lamp.kit_green ? 'lamp-on' : (lamp.verdict === 'over_budget' ? 'lamp-off-over' : 'lamp-off-unknown')]"
                :data-testid="'kit-lamp-' + lamp.berth_id" role="img"
                :aria-label="lampText(lamp)"></span>
          <div class="kit-meta">
            <div class="kit-berth">{{ lamp.berth_code }} · {{ lamp.berth_name }}</div>
            <div class="kit-state" :data-testid="'kit-state-' + lamp.berth_id">{{ lampText(lamp) }}</div>
            <div class="kit-read mono">
              <template v-if="lamp.bps != null">{{ lamp.bps }} / 预算 {{ lamp.budget_bps }} bps</template>
              <template v-else>暂无采样</template>
              <span v-if="lamp.sample_ref"> · 样本 {{ lamp.sample_ref }}</span>
              <span v-else-if="lamp.sample_id != null"> · 样本 #{{ lamp.sample_id }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="selected-lamp" v-if="selectedLamp" role="status" data-testid="selected-kit-lamp"
           :class="selectedLamp.kit_green ? 'sel-green' : 'sel-red'">
        当前录入泊位：<strong>{{ selectedLamp.berth_code }}</strong> —— {{ lampText(selectedLamp) }}
      </div>

      <div class="inline-form">
        <label>泊位
          <select v-model="form.berth_id" data-testid="lineperf-berth">
            <option v-for="b in berths" :key="b.id" :value="b.id">{{ b.code }} · {{ b.name }}</option>
          </select>
        </label>
        <label>实测 bps<input v-model="form.bps" type="number" placeholder="实测 bps" data-testid="lineperf-bps" /></label>
        <label>预算 bps<input v-model="form.budget_bps" type="number" placeholder="预算 bps" data-testid="lineperf-budget" /></label>
        <label>样本编号<input v-model="form.sample_ref" placeholder="如 QY-BPS-OVER-14" data-testid="lineperf-ref" /></label>
        <button class="primary" :disabled="submitting" data-testid="lineperf-submit" @click="sample">{{ submitting ? '录入中…' : '录入采样' }}</button>
      </div>
      <table>
        <thead><tr><th>泊位</th><th>样本</th><th>实测</th><th>预算</th><th>稳定</th><th>齐套灯</th><th>时间</th></tr></thead>
        <tbody>
          <tr v-for="s in board.samples" :key="s.id" :data-testid="'sample-row-' + s.id">
            <td>{{ s.berth_code }}</td>
            <td class="mono small">{{ s.sample_ref || ('#' + s.id) }}</td>
            <td>{{ s.bps }}</td>
            <td>{{ s.budget_bps }}</td>
            <td>{{ s.stable_label }}</td>
            <td>
              <span :class="['pill', s.lamp_on ? 'ok' : 'warn']"
                    :data-testid="'row-kit-' + s.id"
                    :data-kit-green="s.lamp_on ? 'true' : 'false'">{{ s.kit_label }}</span>
            </td>
            <td>{{ s.sampled_at }}</td>
          </tr>
        </tbody>
      </table>
      <div v-html="helpHtml"></div>
    </section>`,
  });

  window.CobsquayViews = {
    LoginView,
    FeedView,
    SandboxView,
    FormalView,
    RefuseView,
    LinePerfView,
  };
})();