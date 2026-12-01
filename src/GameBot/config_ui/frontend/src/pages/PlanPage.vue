<template>
  <div class="page-plan">
    <div class="main-inner">
      <div class="main-head">
        <div>
          <div class="main-title">{{ activePlanName }}<span class="title-owner" v-if="activePlanAccount" :style="ownerColor">{{ activePlanAccount }}</span></div>
          <div class="main-crumb">任务类型「{{ typeLabel }}」 · 上次修改于 2026-11-25 21:14</div>
        </div>
        <div class="head-actions">
          <n-tooltip trigger="hover" :width="320">
            <template #trigger>
              <span class="usage-info"><n-icon :size="18"><HintIcon /></n-icon><span class="usage-info-text">使用说明</span></span>
            </template>
            <span class="usage-text">{{ usageText }}</span>
          </n-tooltip>
          <div class="save-wrap">
            <n-button
              :type="store.dirty ? 'primary' : 'default'"
              :disabled="!store.dirty"
              class="save-btn"
              @click="onSave()"
            >
              保存
              <span v-if="store.dirty" class="dirty-dot" title="有未保存修改"></span>
            </n-button>
            <span v-if="store.dirty" class="dirty-hint">未保存！</span>
          </div>
          <n-tooltip trigger="hover">
            <template #trigger>
              <n-button class="hd-btn">复制任务</n-button>
            </template>
            以当前任务的配置创建一个新任务
          </n-tooltip>
          <n-popconfirm @positive-click="store.removePlan(store.activePlanId)" positive-text="删除" negative-text="取消">
            <template #trigger>
              <n-tooltip trigger="hover">
                <template #trigger>
                  <n-button class="hd-btn hd-danger">删除任务</n-button>
                </template>
                删除当前任务，删除后不可恢复
              </n-tooltip>
            </template>
            删除任务「{{ activePlanName }}」？此操作不可撤销
          </n-popconfirm>
          <n-tooltip trigger="hover">
            <template #trigger>
              <n-button type="primary" @click="onStart">
                <template #icon><n-icon :size="11"><PlayIcon /></n-icon></template>
                启动
              </n-button>
            </template>
            使用当前配置启动脚本
          </n-tooltip>
        </div>
      </div>

      <div class="cards-scroll">
        <div class="cards">
        <div class="col-left">
          <!-- 任务配置 -->
          <n-card class="gb-card card-basic" :bordered="true">
            <template #header>
              <div class="gb-card-title">常用配置</div>
            </template>
            <!-- endless（多局无尽 / 圣痕兜底） -->
            <template v-if="ptype === 'endless'">
              <div class="form-grid">
                <div class="grid-cell">
                  <div class="g-label">玩家名<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>平台上的玩家昵称（在房间里看到的自己的名字）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.form.account" :options="store.accountOptions" size="medium" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">英雄<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>无需特定英雄时可留空，选择英雄并配置技能池后可在路线中使用相应技能</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select :value="store.heroKey" :options="store.heroOptions" size="medium" @update:value="store.setHero" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">局数</div>
                  <div class="g-ctrl">
                    <n-input-number :value="store.form.games" @update:value="v => store.form.games = v ?? 0" :min="1" :max="999" size="medium" button-placement="both" style="width:110px" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">层数<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>按起始层自动判断：≥15层重置为15层（地图VIP专属功能，非VIP无法使用）；&lt;15层重置为1层（需保证至少有10万金币）</n-tooltip></div>
                  <div class="g-ctrl level-range">
                    <n-input-number :value="store.form.min_level" @update:value="v => store.form.min_level = v ?? 0" :min="1" size="medium" :show-button="false" :class="{ 'input-invalid': levelError }" />
                    <span class="level-dash">-</span>
                    <n-input-number :value="store.form.max_level" @update:value="v => store.form.max_level = v ?? 0" :min="1" size="medium" :show-button="false" :class="{ 'input-invalid': levelError }" />
                    
                  </div>
                
                  <div v-if="levelError" class="cell-error">起始层不能大于结束层！</div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">读档代码<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>英雄存档读取代令：进局后聊天框输入此指令读取存档进度（如 -load3）</n-tooltip></div>
                  <div class="g-ctrl" style="display:flex;align-items:center">
                    <n-input v-model:value="store.form.load_save" placeholder="如 -load3" size="medium" clearable :class="{ 'input-invalid': loadSaveInvalid }" />
                    <span v-if="loadSaveInvalid" class="field-error">{{ store.form.load_save?.trim() ? '须以 -load 开头！' : '必填！' }}</span>
                  </div>
                </div>
              </div>
            </template>

            <!-- endless_single（局内无尽）：玩家手动开局读档学技能，脚本只管局内刷怪循环 -->
            <template v-else-if="ptype === 'endless_single'">
              <div class="form-grid">
                <div class="grid-cell">
                  <div class="g-label">玩家名<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>平台上的玩家昵称（在房间里看到的自己的名字）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.endlessSingleForm.account" :options="store.accountOptions" size="medium" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">英雄<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>无需特定英雄时可留空，选择英雄并配置技能池后可在路线中使用相应技能</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select :value="store.heroKey" :options="store.heroOptions" size="medium" @update:value="store.setHero" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">层数<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>按起始层自动判断：≥15层重置为15层（地图VIP专属功能，非VIP无法使用）；<15层重置为1层（需保证至少有10万金币）</n-tooltip></div>
                  <div class="g-ctrl level-range">
                    <n-input-number :value="store.endlessSingleForm.min_level" @update:value="v => store.endlessSingleForm.min_level = v ?? 0" :min="1" size="medium" :show-button="false" :class="{ 'input-invalid': levelErrorSingle }" />
                    <span class="level-dash">-</span>
                    <n-input-number :value="store.endlessSingleForm.max_level" @update:value="v => store.endlessSingleForm.max_level = v ?? 0" :min="1" size="medium" :show-button="false" :class="{ 'input-invalid': levelErrorSingle }" />
                    
                  </div>
                
                  <div v-if="levelErrorSingle" class="cell-error">起始层不能大于结束层！</div>
                </div>
              </div>
            </template>

            <!-- patrol（巡逻拾荒 / 刷装备） -->
            <template v-else-if="ptype === 'patrol'">
              <div class="form-grid">
                <div class="grid-cell">
                  <div class="g-label">玩家名<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>平台上的玩家昵称（在房间里看到的自己的名字）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.patrolForm.account" :options="store.accountOptions" size="medium" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">英雄<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>无需特定英雄时可留空，选择英雄并配置技能池后可在路线中使用相应技能</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select :value="store.heroKey || null" :options="store.heroOptions" size="medium" clearable placeholder="无需特定英雄" @update:value="store.setHero" />
                  </div>
                </div>
              </div>
              <!-- 目标装备清单 -->
              <div class="equip-section">
                <div class="sec-head"><div class="sec-title">目标装备<span v-if="equipInvalid" class="inline-error">存在未填装备名的行！</span></div></div>
                <div class="equip-list">
                  <div v-for="(t, i) in store.patrolTargets" :key="i" class="equip-unit" :class="{ 'equip-invalid': equipInvalid && !t.name?.trim() }">
                    <n-input v-model:value="t.name" placeholder="装备名" size="small" class="eu-name" :bordered="false" />
                    <n-input-number v-model:value="t.count" :min="1" size="small" :show-button="false" class="eu-count" :bordered="false">
                      <template #suffix><span class="unit-suffix">件</span></template>
                    </n-input-number>
                    <span class="eu-del" title="移除" @click="store.removePatrolTarget(i)"><n-icon :size="11"><CloseIcon /></n-icon></span>
                  </div>
                  <n-button size="small" tertiary dashed class="equip-add" @click="store.addPatrolTarget">
                    <template #icon><n-icon :size="12"><AddIcon /></n-icon></template>
                    添加装备
                  </n-button>
                </div>
              </div>
            </template>

            <!-- fishing（钓鱼挂机） -->
            <template v-else-if="ptype === 'fishing'">
              <div class="form-grid">
                <div class="grid-cell">
                  <div class="g-label">玩家名<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>平台上的玩家昵称（在房间里看到的自己的名字）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.fishingForm.account" :options="store.accountOptions" size="medium" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">抛竿次数<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>钓鱼次数（成功率90%以上，需留容错，日常任务建议设为50）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-input-number :value="store.fishingForm.max_times" @update:value="v => store.fishingForm.max_times = v ?? 0" :min="1" size="medium" :show-button="false" style="width:100%" />
                  </div>
                </div>
              </div>
            </template>

            <!-- wind_dragon（圣骑士风龙）：响应式轮询任务，技能列表在动作配置卡编辑 -->
            <template v-else-if="ptype === 'wind_dragon'">
              <div class="form-grid">
                <div class="grid-cell">
                  <div class="g-label">玩家名<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>平台上的玩家昵称（在房间里看到的自己的名字）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.windDragonForm.account" :options="store.accountOptions" size="medium" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">英雄<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>无需特定英雄时可留空，选择英雄并配置技能池后可在路线中使用相应技能</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select :value="store.heroKey" :options="store.heroOptions" size="medium" @update:value="store.setHero" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">打BOSS轮数<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>一轮 = 走位开BOSS + 打到BOSS死，0 不限</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-input-number :value="store.windDragonForm.max_times" @update:value="v => store.windDragonForm.max_times = v ?? 0" :min="0" size="medium" :show-button="false" style="width:100%" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">喂食检测间隔<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>检测宠物饱腹度并自动喂食的间隔（秒）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-input-number :value="store.windDragonForm.pet_feed_interval" @update:value="v => store.windDragonForm.pet_feed_interval = v ?? 0" :min="0" size="medium" :show-button="false" style="width:100%">
                      <template #suffix><span class="unit-suffix">秒</span></template>
                    </n-input-number>
                  </div>
                </div>
              </div>
            </template>

            <!-- game_count（刷局数）：多局挂机，开局挂满时长即有效局 -->
            <template v-else-if="ptype === 'game_count'">
              <div class="form-grid">
                <div class="grid-cell">
                  <div class="g-label">玩家名<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>平台上的玩家昵称（在房间里看到的自己的名字）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.gameCountForm.account" :options="store.accountOptions" size="medium" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">局数</div>
                  <div class="g-ctrl">
                    <n-input-number :value="store.gameCountForm.games" @update:value="v => store.gameCountForm.games = v ?? 0" :min="1" :max="999" size="medium" button-placement="both" style="width:100%" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">每局挂机<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>选完难度后挂机时长，挂满才算有效局</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-input-number :value="store.gameCountForm.idle_time" @update:value="v => store.gameCountForm.idle_time = v ?? 0" :min="0" size="medium" :show-button="false" style="width:100%">
                      <template #suffix><span class="unit-suffix">秒</span></template>
                    </n-input-number>
                  </div>
                </div>
              </div>
            </template>

            <!-- timed_quit（定时退出）：每日定点退出 war3 回 KK 房间 -->
            <template v-else-if="ptype === 'timed_quit'">
              <div class="form-grid">
                <div class="grid-cell">
                  <div class="g-label">玩家名<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>平台上的玩家昵称（在房间里看到的自己的名字）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.timedQuitForm.account" :options="store.accountOptions" size="medium" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">退出时间<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>到该时间退出 war3 回 KK 房间（一次性触发）；启动时已过点则立即执行</n-tooltip></div>
                  <div class="g-ctrl" style="display:flex;align-items:center">
                    <n-date-picker v-model:value="store.timedQuitForm.quit_time" type="datetime" size="medium" placeholder="选择退出时间" style="width:100%" :class="{ 'input-invalid': quitTimeInvalid }" />
                    <span v-if="quitTimeInvalid" class="field-error">必填！</span>
                  </div>
                </div>
              </div>
            </template>

            <!-- ingame_special（局内特殊）：组合任务——每日声望→钓鱼，开关式子流程 -->
            <template v-else-if="ptype === 'ingame_special'">
              <div class="form-grid">
                <div class="grid-cell">
                  <div class="g-label">玩家名<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>平台上的玩家昵称（在房间里看到的自己的名字）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.specialForm.account" :options="store.accountOptions" size="medium" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">英雄<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>无需特定英雄时可留空，选择英雄并配置技能池后可在路线中使用相应技能</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select :value="store.heroKey" :options="store.heroOptions" size="medium" @update:value="store.setHero" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">每日声望</div>
                  <div class="g-ctrl">
                    <n-switch v-model:value="store.specialForm.enable_reputation" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">钓鱼</div>
                  <div class="g-ctrl">
                    <n-switch v-model:value="store.specialForm.enable_fishing" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">抛竿次数</div>
                  <div class="g-ctrl">
                    <n-input-number :value="store.specialForm.fish_max_times" @update:value="v => store.specialForm.fish_max_times = v ?? 0" :min="1" size="medium" :show-button="false" style="width:100%" :disabled="!store.specialForm.enable_fishing" />
                  </div>
                </div>
              </div>
            </template>

            <!-- reputation（每日声望）：黑石城+森之城两段，各自开关 -->
            <template v-else-if="ptype === 'reputation'">
              <div class="form-grid">
                <div class="grid-cell">
                  <div class="g-label">玩家名<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>平台上的玩家昵称（在房间里看到的自己的名字）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.reputationForm.account" :options="store.accountOptions" size="medium" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">英雄<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>无需特定英雄时可留空，选择英雄并配置技能池后可在路线中使用相应技能</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select :value="store.heroKey || null" :options="store.heroOptions" size="medium" clearable placeholder="无需特定英雄" @update:value="store.setHero" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">黑石城声望</div>
                  <div class="g-ctrl">
                    <n-switch v-model:value="store.reputationForm.enable_blackstone" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">森之城声望</div>
                  <div class="g-ctrl">
                    <n-switch v-model:value="store.reputationForm.enable_forest" />
                  </div>
                </div>
              </div>
            </template>

            <!-- personal（个人成就）：接多个原子任务→共享路线同时完成→依次提交计次 -->
            <template v-else-if="ptype === 'personal'">
              <div class="form-grid">
                <div class="grid-cell">
                  <div class="g-label">玩家名<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>平台上的玩家昵称（在房间里看到的自己的名字）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.personalForm.account" :options="store.accountOptions" size="medium" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">英雄<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>无需特定英雄时可留空，选择英雄并配置技能池后可在路线中使用相应技能</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select :value="store.heroKey || null" :options="store.heroOptions" size="medium" clearable placeholder="无需特定英雄" @update:value="store.setHero" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">完成次数<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>需完成的个人任务总次数；每轮完成 N 个原子任务计 N 次</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-input-number :value="store.personalForm.task_times" @update:value="v => store.personalForm.task_times = v ?? 0" :min="1" size="medium" :show-button="false" style="width:100%" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">原子任务<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>一次性接取的原子任务（地图固有内容）；接取顺序固定——小炎蛇需本局先完成过毒蛇</n-tooltip></div>
                  <div class="g-ctrl atomic-list">
                    <span v-for="a in store.atomicTasks" :key="a.key" class="atomic-tag">{{ a.key }}</span>
                  </div>
                </div>
              </div>
            </template>

            <!-- stigmata（圣痕强化）：真实字段 combat_mode -->
            <template v-else>
              <div class="form-grid">
                <div class="grid-cell">
                  <div class="g-label">玩家名<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>平台上的玩家昵称（在房间里看到的自己的名字）</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.stigmataForm.account" :options="store.accountOptions" size="medium" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">英雄<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>无需特定英雄时可留空，选择英雄并配置技能池后可在路线中使用相应技能</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select :value="store.heroKey || null" :options="store.heroOptions" size="medium" clearable placeholder="无需特定英雄" @update:value="store.setHero" />
                  </div>
                </div>
                <div class="grid-cell">
                  <div class="g-label">战斗模式<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>遇怪战斗方式：全程平A，或按技能池循环施放技能</n-tooltip></div>
                  <div class="g-ctrl">
                    <n-select v-model:value="store.stigmataForm.combat_mode" :options="[
                      { label: '全程平A', value: 'auto_attack' },
                      { label: '自动施法', value: 'cast_skills' }
                    ]" size="medium" />
                  </div>
                </div>
              </div>
            </template>
          </n-card>

          <!-- 英雄配置 -->
          <n-card class="gb-card card-hero" :bordered="true">
            <template #header>
              <div class="gb-card-title">英雄配置</div>
            </template>

            <!-- 英雄无关任务：钓鱼/刷局数/定时退出不依赖英雄与技能配置 -->
            <div v-if="HERO_FREE_TYPES.has(ptype)" class="fishing-hero-note">
              {{ heroFreeNote }}
            </div>

            <template v-else>
            <!-- 五个小节各自一张内嵌小卡片：上排物品栏+技能池，下排圣痕+神碎+卡牌，两行弹性铺满 -->
            <div class="hero-row">
              <!-- 物品栏（2列×3行，对齐游戏内结构） -->
              <div class="sub-card inv-card">
                <div class="sub-title">物品栏<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>{{ invHint }}</n-tooltip><span v-if="fishingRodMissing" class="inline-error">缺少鱼竿，无法钓鱼！</span></div>
                <div class="inv-grid">
                  <template v-for="s in store.invSlots" :key="s.slot">
                    <!-- 第6格（拾取）固定不可配置：不弹选择器，视觉弱化 -->
                    <div v-if="s.slot === 5" class="slot fixed" title="不可编辑">
                      <div
                        class="slot-box"
                        :style="s.item ? { background: catalogOf(s.item)?.bg, color: catalogOf(s.item)?.color } : {}"
                      >
                        <span class="slot-key">{{ s.slot + 1 }}</span>
                        <template v-if="s.item">{{ catalogOf(s.item)?.char }}</template>
                      </div>
                      <div class="slot-name">{{ catalogOf(s.item)?.name ?? '空' }}</div>
                    </div>
                    <n-popover
                      v-else
                      trigger="click" placement="bottom-start" :to="false"
                      :show="pickerSlot === s.slot"
                      @update:show="v => onPickerToggle(s.slot, v)"
                    >
                      <template #trigger>
                        <div class="slot" :class="{ empty: !s.item }" :title="catalogOf(s.item)?.name ?? undefined">
                          <div
                            class="slot-box"
                            :style="s.item ? { background: catalogOf(s.item)?.bg, color: catalogOf(s.item)?.color } : {}"
                          >
                            <span class="slot-key">{{ s.slot + 1 }}</span>
                            <template v-if="s.item">{{ catalogOf(s.item)?.char }}</template>
                            <template v-else><span class="slot-plus">+</span></template>
                          </div>
                          <div class="slot-name" :style="!s.item ? 'color:#7a7468' : ''">{{ catalogOf(s.item)?.name ?? '空' }}</div>
                        </div>
                      </template>
                      <div class="picker">
                        <div
                          v-for="it in pickerCatalog" :key="it.key"
                          class="picker-item" :class="{ active: s.item === it.key }"
                          @click="pickItem(s.slot, it.key)"
                        >
                          <span class="picker-swatch" :style="{ background: it.bg, color: it.color }">{{ it.char }}</span>
                          <span class="picker-name">{{ it.name }}</span>
                        </div>
                        <div class="picker-item picker-clear" @click="pickItem(s.slot, null)">清空此格</div>
                      </div>
                    </n-popover>
                  </template>
                </div>
              </div>

              <!-- 技能池：固定五格 Q/W/E/R/T；组合英雄的候选随已有链自动收敛 -->
              <div v-if="ptype !== 'fishing' && store.heroKey" class="sub-card skill-card-block">
                <div class="sub-title">技能池<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>配置任务所需的技能</n-tooltip></div>
                <div class="skill-chain-list">
                  <div v-for="key in SKILL_SLOT_KEYS" :key="key" class="chain-row">
                    <span class="key-badge">{{ key }}</span>
                    <n-select
                      class="chain-select" size="medium" filterable clearable v-toggle-close
                      :value="store.skillKeys[key]" :options="slotOptions(key)" placeholder="不使用"
                      @update:value="store.setSkillKey(key, $event)"
                    />
                  </div>
                </div>
              </div>

              <!-- 圣痕：纵向行单选，再点取消；无选中 = 不启用 -->
              <div v-if="ptype === 'endless'" class="sub-card stig-card">
                <div class="sub-title">圣痕<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>选择使用哪套圣痕（必须与游戏中的一致）</n-tooltip></div>
                <div class="stig-rows">
                  <div
                    v-for="i in 3" :key="i"
                    class="stig-row" :class="{ on: store.stigmataSet === i }"
                    @click="store.setStigmataSet(i)"
                  >使用第{{ i }}套</div>
                </div>
              </div>

              <!-- 神碎：3 页并排，每页 4 个长条位置；条右端迷你吸收开关（全矩阵单选） -->
              <div v-if="ptype === 'endless'" class="sub-card shard-card">
                <div class="sub-title">神碎<n-tooltip trigger="hover" :width="320"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>选择相应位置的神碎，如果能共鸣，则自动激活共鸣，可以选择吸收神碎，但会覆盖该位置神碎，必须慎重！激活与吸收同位置互斥：已激活的位置不能吸收覆盖，已设吸收的位置不能激活</n-tooltip><span class="sub-hint">已选 {{ store.shardPages.use_index.length }}/4</span></div>
                <div class="shard-matrix">
                  <div v-for="page in 3" :key="page" class="shard-page">
                    <div class="shard-page-label">第{{ page }}页</div>
                    <div class="shard-col">
                      <div
                        v-for="pos in 4" :key="pos"
                        class="shard-bar"
                        :class="{ on: shardHas(page, pos) }"
                        :title="`第${page}页 · 位置${pos}`"
                        @click="onToggleShardPos(page, pos)"
                      >
                        <span class="shard-bar-label">位置{{ pos }}</span>
                        <span class="shard-absorb" :class="{ on: isAbsorbPos(page, pos) }" @click.stop="onToggleAbsorb(page, pos)">
                          <span class="absorb-text">吸收</span>
                          <span class="mini-switch" :class="{ on: isAbsorbPos(page, pos) }"><span class="mini-knob"></span></span>
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <!-- 卡牌：5行×7列矩阵（多选） -->
              <div v-if="ptype === 'endless'" class="sub-card card-card">
                <div class="sub-title">卡牌<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>装备对应位置的卡牌</n-tooltip><span class="sub-hint">已选 {{ store.cardGrid.use_index.length }}/8</span></div>
                <div class="card-matrix">
                  <template v-for="r in 5" :key="r">
                    <div
                      v-for="c in 7" :key="c"
                      class="card-cell" :class="{ on: cardHas(r, c) }"
                      @click="store.toggleCardPos(r, c)"
                    ></div>
                  </template>
                </div>
              </div>

            </div>
            </template>
          </n-card>


        </div>

          <!-- 路线/动作配置：有路线的任务叫路线配置，无路线叫动作配置；
               fishing 无动作序列、wind_dragon 动作无需开放、game_count/timed_quit 无局内行为，整卡不渲染 -->
          <n-card v-if="ROUTE_TYPES.has(ptype)" class="gb-card card-route" :bordered="true" :content-style="routeOpen ? '' : 'padding: 0'">
            <template #header>
              <div class="gb-card-title adv-title" @click="routeOpen = !routeOpen">
                <ChevronToggle :open="routeOpen" />
                <span>{{ routeCardTitle }}</span><span v-if="routeMissingDeps.length" class="route-deps-warn">{{ routeMissingDeps.join('；') }}，无法使用！</span>
              </div>
            </template>
            <template v-if="ptype === 'endless' || ptype === 'endless_single' || ptype === 'personal'" #header-extra>
              <n-popconfirm @positive-click="store.clearRoutePoints()">
                <template #trigger>
                  <n-tooltip trigger="hover">
                    <template #trigger>
                      <n-button size="small" class="hd-btn hd-danger">全部删除</n-button>
                    </template>
                    删除当前动作配置的所有节点
                  </n-tooltip>
                </template>
                清空全部路线点？清空后从零设计自己的路线。
              </n-popconfirm>
            </template>
            <div v-show="routeOpen">
            <!-- patrol：预设下拉行（节点卡片流为只读预览） -->
            <div v-if="ptype === 'patrol'" class="form-row route-scheme-row">
              <div class="f-label">巡逻路线<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>切换预设将整体替换当前路线为副本，之后随方案独立演化</n-tooltip></div>
              <div class="f-ctrl route-scheme-ctrl">
                <n-select
                  :value="store.patrolForm.route_scheme" :options="store.routeSchemeOptions" size="medium"
                  @update:value="v => store.applyPatrolScheme(v)"
                />
              </div>
            </div>

            <!-- 节点卡片流：一个节点一张卡，按容器宽度自动列数；patrol 只读；可拖拽排序 -->
            <div class="pt-grid">
              <div
                v-for="(pt, pi) in routeCardPoints" :key="pt.index"
                class="pt-card"
                :class="{ readonly: routeReadonly, 'drop-before': dragOverPos === pi && !dropAfter, 'drop-after': dragOverPos === pi && dropAfter, dragging: dragFromPos === pi }"
                :data-pos="pi"
                @mousedown="onCardMouseDown(pi, pt, $event)"
              >
                <!-- 删除：卡片右上角对角悬浮圆形小按钮（CSS 绘制 ×），仅 hover 卡片弹性浮现 -->
                <span v-if="!routeReadonly" class="pt-del" title="删除节点" @click.stop="store.removeRoutePoint(pt.index)"></span>
                <!-- 左/右缘中点插入按钮，仅 hover 浮现 -->
                <span v-if="!routeReadonly" class="pt-insert pt-insert-l" title="在此前插入节点" @click.stop="store.insertRoutePoint(pi)"></span>
                <span v-if="!routeReadonly" class="pt-insert pt-insert-r" title="在此后插入节点" @click.stop="store.insertRoutePoint(pi + 1)"></span>
                <!-- 只读预览（patrol/stigmata 预设路线）：紧凑文本展示，不渲染编辑控件 -->
                <template v-if="routeReadonly">
                  <div class="pt-head">
                    <span class="pt-badge">{{ pt.index }}</span>
                    <span class="pt-ro-desc">{{ pt.desc || '未命名节点' }}</span>
                  </div>
                  <div class="pt-ro-line">
                    窗口 {{ pt.coords?.[0] ?? '—' }}, {{ pt.coords?.[1] ?? '—' }}
                    <template v-if="pt.mini_coords"> · 小地图 {{ pt.mini_coords[0] }}, {{ pt.mini_coords[1] }}</template>
                  </div>
                  <div class="pt-ro-line">停留 {{ pt.time ?? 0 }} 秒 · {{ store.walkModeOptions.find(o => o.value === pt.walk_mode)?.label ?? '移动' }}</div>
                </template>
                <!-- 头部行：序号徽章 + 节点名 -->
                <div v-else class="pt-head">
                  <span class="pt-badge">{{ pt.index }}</span>
                  <n-input
                    size="small" class="pt-desc" placeholder="节点名" clearable
                    :value="pt.desc" :disabled="routeReadonly"
                    @update:value="v => store.updateRoutePoint(pt.index, { desc: v ?? '' })"
                  />
                </div>
                <!-- 场景行 -->
                <div class="pt-row">
                  <n-select
                    size="small" :value="pt.scene" :options="store.sceneOptions" :disabled="routeReadonly"
                    clearable placeholder="场景（可选）"
                    @update:value="v => store.updateRoutePoint(pt.index, { scene: v })"
                  />
                </div>
                <!-- 坐标行：小标题 + 并排 x/y 双数字框，空即未设置 -->
                <div class="pt-row pt-coords">
                  <div class="pt-field">
                    <span class="pt-flabel">小地图</span>
                    <n-input-number
                      size="small" :show-button="false" placeholder="x" :disabled="routeReadonly"
                      :value="pt.mini_coords?.[0] ?? null"
                      @update:value="v => onPairInput(pt, 'mini_coords', 0, v)"
                    />
                    <n-input-number
                      size="small" :show-button="false" placeholder="y" :disabled="routeReadonly"
                      :value="pt.mini_coords?.[1] ?? null"
                      @update:value="v => onPairInput(pt, 'mini_coords', 1, v)"
                    />
                  </div>
                  <div class="pt-field">
                    <span class="pt-flabel">窗口</span>
                    <n-input-number
                      size="small" :show-button="false" placeholder="x" :disabled="routeReadonly"
                      :value="pt.coords?.[0] ?? null"
                      @update:value="v => onPairInput(pt, 'coords', 0, v)"
                    />
                    <n-input-number
                      size="small" :show-button="false" placeholder="y" :disabled="routeReadonly"
                      :value="pt.coords?.[1] ?? null"
                      @update:value="v => onPairInput(pt, 'coords', 1, v)"
                    />
                  </div>
                </div>
                <!-- 参数行：停留秒数 + 移动方式 -->
                <div class="pt-row pt-params">
                  <div class="pt-field pt-field-time">
                    <span class="pt-flabel">停留</span>
                    <n-input-number
                      size="small" :min="0" :show-button="false" style="width:100%"
                      :value="pt.time" :disabled="routeReadonly"
                      @update:value="v => store.updateRoutePoint(pt.index, { time: v ?? 0 })"
                    >
                      <template #suffix><span class="unit-suffix">秒</span></template>
                    </n-input-number>
                  </div>
                  <div class="pt-field pt-field-grow">
                    <span class="pt-flabel">移动方式</span>
                    <n-select
                      size="small" :value="pt.walk_mode" :options="store.walkModeOptions" :disabled="routeReadonly"
                      @update:value="v => store.updateRoutePoint(pt.index, { walk_mode: v })"
                    />
                  </div>
                </div>
                <!-- 动作区：chips 用 → 串联执行顺序 -->
                <div class="pt-actions">
                  <template v-for="(act, ai) in pt.actions" :key="ai">
                    <span
                      class="pt-chip"
                      :class="{ 'chip-item': act.type === 'item', 'chip-msg': act.type === 'msg' }"
                      :title="actionTitle(act)"
                    >
                      {{ actionLabel(act) }}
                      <span v-if="!routeReadonly" class="pt-chip-x" @click="store.removePointAction(pt.index, ai)">×</span>
                    </span>
                    <span v-if="ai < pt.actions.length - 1" class="pt-arrow">→</span>
                  </template>
                  <span v-if="!pt.actions.length" class="pt-noaction">无动作</span>
                  <n-popover
                    v-if="!routeReadonly"
                    trigger="click" placement="top-start"
                    :show="actionPopFor === pt.index"
                    @update:show="v => onActionPopToggle(pt.index, v)"
                  >
                    <template #trigger>
                      <span class="pt-add-action">+ 加动作</span>
                    </template>
                    <div class="pe-pop">
                      <n-select size="small" v-model:value="actionType" :options="actionTypeOptions" placeholder="类型" />
                      <!-- 技能：英雄技能池下拉（拼音排序） -->
                      <n-select
                        v-if="actionType === 'skill'"
                        size="small" v-model:value="actionName" :options="skillNameOptions"
                        placeholder="选择技能" clearable filterable v-toggle-close
                      />
                      <!-- 物品：物品表下拉（拼音排序） -->
                      <n-select
                        v-else-if="actionType === 'item'"
                        size="small" v-model:value="actionName" :options="itemNameOptions"
                        placeholder="选择物品" clearable filterable v-toggle-close
                      />
                      <!-- 消息：文本输入 -->
                      <n-input
                        v-else-if="actionType === 'msg'"
                        size="small" v-model:value="actionName" clearable
                        placeholder="输入聊天消息，如 -rw、-rpg5 等"
                      />
                      <!-- 目标坐标双框：仅当选中的技能/物品需要落点时显示（必填） -->
                      <div v-if="(actionType === 'skill' || actionType === 'item') && actionNeedTarget" class="pe-target">
                        <span class="pt-flabel">目标<span class="req-star">*</span></span>
                        <n-input-number size="small" :show-button="false" placeholder="x" v-model:value="actionTargetX" />
                        <n-input-number size="small" :show-button="false" placeholder="y" v-model:value="actionTargetY" />
                      </div>
                      <n-button size="small" type="primary" :disabled="!actionValid" @click="confirmAddAction(pt.index)">确定</n-button>
                    </div>
                  </n-popover>
                </div>
              </div>
              <!-- 末尾常驻虚线添加卡片（patrol 只读不显示） -->
              <div v-if="!routeReadonly" class="pt-add-card" @click="store.addRoutePoint()">
                <span class="pt-add-plus">+</span>
                <span class="pt-add-text">添加节点</span>
              </div>
            </div>
            </div>
          </n-card>

          <!-- 高级配置 -->
          <n-card v-if="ADV_VISIBLE.has(ptype)" class="gb-card card-adv" :bordered="true" :content-style="advOpen ? '' : 'padding: 0'">
            <template #header>
              <div class="gb-card-title adv-title" @click="advOpen = !advOpen">
                <ChevronToggle :open="advOpen" />
                <span>其他配置</span>
              </div>
            </template>
            <div v-show="advOpen" class="adv-body">
            <!-- endless -->
            <template v-if="ptype === 'endless'">
              <div class="form-row">
                <div class="f-label">用水晶层<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>从该层开始使用魔法水晶</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.form.use_shard_floor" @update:value="v => store.form.use_shard_floor = v ?? 0" :min="1" size="medium" :show-button="false" style="width:100%">
                    <template #prefix><span class="unit-suffix">≥</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">用血瓶层<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>从该层开始喝血药</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.form.drink_floor" @update:value="v => store.form.drink_floor = v ?? 0" :min="1" size="medium" :show-button="false" style="width:100%">
                    <template #prefix><span class="unit-suffix">≥</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">喂食间隔<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>宠物自动喂食间隔（秒），防止宠物饥饿逃亡</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.form.pet_feed_interval" @update:value="v => store.form.pet_feed_interval = v ?? 0" :min="0" size="medium" :show-button="false" style="width:100%">
                    <template #suffix><span class="unit-suffix">秒</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">运行模式<n-tooltip trigger="hover" :width="340"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template><span class="usage-text"><span class="rm-line"><b>前台</b>：脚本控制的窗口必须被聚焦、不能被遮挡、玩家不能操作电脑、同一时间只能有一个前台脚本在运行</span><span class="rm-line"><b>后台</b>：脚本控制的窗口可以被遮挡、不能移出屏幕、最小化，可以正常使用电脑，但不要锁定鼠标（可以在平台设置里将“窗口化时锁定鼠标”取消选中）</span></span></n-tooltip></div>
                <div class="f-ctrl">
                  <n-select v-model:value="store.form.bind_mode" :options="[
                    { label: '前台', value: 'foreground' },
                    { label: '后台', value: 'background' }
                  ]" size="medium" />
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">地图难度</div>
                <div class="f-ctrl">
                  <n-select v-model:value="store.form.difficulty" :options="store.difficultyOptions" size="medium" />
                </div>
              </div>
            </template>

            <!-- endless_single：局内刷怪循环参数（无重置CD/局数——玩家手动开局） -->
            <template v-else-if="ptype === 'endless_single'">
              <div class="form-row">
                <div class="f-label">用水晶层<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>从该层开始使用魔法水晶</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.endlessSingleForm.use_shard_floor" @update:value="v => store.endlessSingleForm.use_shard_floor = v ?? 0" :min="1" size="medium" :show-button="false" style="width:100%">
                    <template #prefix><span class="unit-suffix">≥</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">用血瓶层<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>从该层开始喝血药</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.endlessSingleForm.drink_floor" @update:value="v => store.endlessSingleForm.drink_floor = v ?? 0" :min="1" size="medium" :show-button="false" style="width:100%">
                    <template #prefix><span class="unit-suffix">≥</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">喂食间隔<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>宠物自动喂食间隔（秒），防止宠物饥饿逃亡</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.endlessSingleForm.pet_feed_interval" @update:value="v => store.endlessSingleForm.pet_feed_interval = v ?? 0" :min="0" size="medium" :show-button="false" style="width:100%">
                    <template #suffix><span class="unit-suffix">秒</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">运行模式<n-tooltip trigger="hover" :width="340"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template><span class="usage-text"><span class="rm-line"><b>前台</b>：脚本控制的窗口必须被聚焦、不能被遮挡、玩家不能操作电脑、同一时间只能有一个前台脚本在运行</span><span class="rm-line"><b>后台</b>：脚本控制的窗口可以被遮挡、不能移出屏幕、最小化，可以正常使用电脑，但不要锁定鼠标（可以在平台设置里将“窗口化时锁定鼠标”取消选中）</span></span></n-tooltip></div>
                <div class="f-ctrl">
                  <n-select v-model:value="store.endlessSingleForm.bind_mode" :options="[
                    { label: '前台', value: 'foreground' },
                    { label: '后台', value: 'background' }
                  ]" size="medium" />
                </div>
              </div>
            </template>

            <!-- patrol：喂食/清理附近间隔 + 地图难度 -->
            <template v-else-if="ptype === 'patrol'">
            </template>

            <!-- fishing：清理附近概率 + 地图难度 -->
            <template v-else-if="ptype === 'fishing'">
              <div class="form-row">
                <div class="f-label">清理地面<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>数字越大清理越频繁（0~1），0=不清理</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.fishingForm.clear_nearby_probability" @update:value="v => store.fishingForm.clear_nearby_probability = v ?? 0" :min="0" :max="1" :step="0.1" size="medium" :show-button="false" style="width:100%" />
                </div>
              </div>
            </template>

            <!-- wind_dragon：轮询/施法时序 + BOSS 流程参数 + 地图难度 -->
            <template v-else-if="ptype === 'wind_dragon'">
              <div class="form-row">
                <div class="f-label">轮询间隔<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>无技能就绪时的轮询间隔，控制"冷却完毕→施放"的感知延迟</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.windDragonForm.poll_interval" @update:value="v => store.windDragonForm.poll_interval = v ?? 0" :min="0" :step="0.1" size="medium" :show-button="false" style="width:100%">
                    <template #suffix><span class="unit-suffix">秒</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">就绪延迟<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>图标检测就绪后等待该时长二次确认再施放，防抖减少提前施放吞键</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.windDragonForm.ready_delay" @update:value="v => store.windDragonForm.ready_delay = v ?? 0" :min="0" :step="0.1" size="medium" :show-button="false" style="width:100%">
                    <template #suffix><span class="unit-suffix">秒</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">施放确认<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>按键后需观察到图标变灰才算生效；超时判吞键重按。必须大于技能最大变灰延迟（实测约2s）</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.windDragonForm.cast_confirm_time" @update:value="v => store.windDragonForm.cast_confirm_time = v ?? 0" :min="0" :step="0.5" size="medium" :show-button="false" style="width:100%">
                    <template #suffix><span class="unit-suffix">秒</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">重选英雄间隔<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>连续无技能就绪超过该秒数按一次F1，防选中丢失卡死</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.windDragonForm.reselect_idle_time" @update:value="v => store.windDragonForm.reselect_idle_time = v ?? 0" :min="0" size="medium" :show-button="false" style="width:100%">
                    <template #suffix><span class="unit-suffix">秒</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">BOSS开启超时<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>开启BOSS后等待BOSS战开始的最长时间，超时按失败处理重试</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.windDragonForm.boss_open_timeout" @update:value="v => store.windDragonForm.boss_open_timeout = v ?? 0" :min="0" size="medium" :show-button="false" style="width:100%">
                    <template #suffix><span class="unit-suffix">秒</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">图标相似度<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>技能图标找图相似度（0~1），冷却时图标变灰与就绪态不匹配</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.windDragonForm.icon_sim" @update:value="v => store.windDragonForm.icon_sim = v ?? 0" :min="0" :max="1" :step="0.01" size="medium" :show-button="false" style="width:100%" />
                </div>
              </div>
            </template>

            <!-- game_count：地图难度（多局专有）+ 前后台 -->
            <template v-else-if="ptype === 'game_count'">
              <div class="form-row">
                <div class="f-label">地图难度<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>多局任务专有：脚本在 war3 大厅选完人后选择</n-tooltip></div>
                <div class="f-ctrl">
                  <n-select v-model:value="store.gameCountForm.difficulty" :options="store.difficultyOptions" size="medium" />
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">运行模式<n-tooltip trigger="hover" :width="340"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template><span class="usage-text"><span class="rm-line"><b>前台</b>：脚本控制的窗口必须被聚焦、不能被遮挡、玩家不能操作电脑、同一时间只能有一个前台脚本在运行</span><span class="rm-line"><b>后台</b>：脚本控制的窗口可以被遮挡、不能移出屏幕、最小化，可以正常使用电脑，但不要锁定鼠标（可以在平台设置里将“窗口化时锁定鼠标”取消选中）</span></span></n-tooltip></div>
                <div class="f-ctrl">
                  <n-select v-model:value="store.gameCountForm.bind_mode" :options="[
                    { label: '前台', value: 'foreground' },
                    { label: '后台', value: 'background' }
                  ]" size="medium" />
                </div>
              </div>
            </template>

            <!-- timed_quit：帧流停滞等待上限 -->
            <template v-else-if="ptype === 'timed_quit'">
              <div class="form-row">
                <div class="f-label">读图等待上限<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>帧流停滞（读图）时等待进游戏/结算页标志的上限秒数，超时存诊断截图跳过</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.timedQuitForm.in_game_wait" @update:value="v => store.timedQuitForm.in_game_wait = v ?? 0" :min="0" size="medium" :show-button="false" style="width:100%">
                    <template #suffix><span class="unit-suffix">秒</span></template>
                  </n-input-number>
                </div>
              </div>
            </template>

            <!-- ingame_special：前后台 -->
            <template v-else-if="ptype === 'ingame_special'">
              <div class="form-row">
                <div class="f-label">运行模式<n-tooltip trigger="hover" :width="340"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template><span class="usage-text"><span class="rm-line"><b>前台</b>：脚本控制的窗口必须被聚焦、不能被遮挡、玩家不能操作电脑、同一时间只能有一个前台脚本在运行</span><span class="rm-line"><b>后台</b>：脚本控制的窗口可以被遮挡、不能移出屏幕、最小化，可以正常使用电脑，但不要锁定鼠标（可以在平台设置里将“窗口化时锁定鼠标”取消选中）</span></span></n-tooltip></div>
                <div class="f-ctrl">
                  <n-select v-model:value="store.specialForm.bind_mode" :options="[
                    { label: '前台', value: 'foreground' },
                    { label: '后台', value: 'background' }
                  ]" size="medium" />
                </div>
              </div>
            </template>

            <!-- reputation：目标声望 + 清理概率 + 前后台 -->
            <template v-else-if="ptype === 'reputation'">
              <div class="form-row">
                <div class="f-label">黑石城目标声望<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>每日声望上限150，达到即停</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.reputationForm.blackstone_target" @update:value="v => store.reputationForm.blackstone_target = v ?? 0" :min="0" size="medium" :show-button="false" style="width:100%" :disabled="!store.reputationForm.enable_blackstone" />
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">森之城目标声望<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>每日声望上限150，达到即停</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.reputationForm.forest_target" @update:value="v => store.reputationForm.forest_target = v ?? 0" :min="0" size="medium" :show-button="false" style="width:100%" :disabled="!store.reputationForm.enable_forest" />
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">清理地面<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>数字越大清理越频繁（0~1），0=不清理</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.reputationForm.clear_nearby_probability" @update:value="v => store.reputationForm.clear_nearby_probability = v ?? 0" :min="0" :max="1" :step="0.05" size="medium" :show-button="false" style="width:100%" />
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">运行模式<n-tooltip trigger="hover" :width="340"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template><span class="usage-text"><span class="rm-line"><b>前台</b>：脚本控制的窗口必须被聚焦、不能被遮挡、玩家不能操作电脑、同一时间只能有一个前台脚本在运行</span><span class="rm-line"><b>后台</b>：脚本控制的窗口可以被遮挡、不能移出屏幕、最小化，可以正常使用电脑，但不要锁定鼠标（可以在平台设置里将“窗口化时锁定鼠标”取消选中）</span></span></n-tooltip></div>
                <div class="f-ctrl">
                  <n-select v-model:value="store.reputationForm.bind_mode" :options="[
                    { label: '前台', value: 'foreground' },
                    { label: '后台', value: 'background' }
                  ]" size="medium" />
                </div>
              </div>
            </template>

            <!-- personal：兜底超时 + 清理概率 + 前后台 -->
            <template v-else-if="ptype === 'personal'">
              <div class="form-row">
                <div class="f-label">路线兜底超时<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>路线走完仍未全部完成的兜底超时</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.personalForm.route_complete_timeout" @update:value="v => store.personalForm.route_complete_timeout = v ?? 0" :min="0" size="medium" :show-button="false" style="width:100%">
                    <template #suffix><span class="unit-suffix">秒</span></template>
                  </n-input-number>
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">清理地面<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>数字越大清理越频繁（0~1），0=不清理</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.personalForm.clear_nearby_probability" @update:value="v => store.personalForm.clear_nearby_probability = v ?? 0" :min="0" :max="1" :step="0.05" size="medium" :show-button="false" style="width:100%" />
                </div>
              </div>
              <div class="form-row">
                <div class="f-label">运行模式<n-tooltip trigger="hover" :width="340"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template><span class="usage-text"><span class="rm-line"><b>前台</b>：脚本控制的窗口必须被聚焦、不能被遮挡、玩家不能操作电脑、同一时间只能有一个前台脚本在运行</span><span class="rm-line"><b>后台</b>：脚本控制的窗口可以被遮挡、不能移出屏幕、最小化，可以正常使用电脑，但不要锁定鼠标（可以在平台设置里将“窗口化时锁定鼠标”取消选中）</span></span></n-tooltip></div>
                <div class="f-ctrl">
                  <n-select v-model:value="store.personalForm.bind_mode" :options="[
                    { label: '前台', value: 'foreground' },
                    { label: '后台', value: 'background' }
                  ]" size="medium" />
                </div>
              </div>
            </template>

            <!-- stigmata：清理附近概率 -->
            <template v-else>
              <div class="form-row">
                <div class="f-label">清理地面<n-tooltip trigger="hover"><template #trigger><n-icon class="hint-icon" :size="16"><HintIcon /></n-icon></template>数字越大清理越频繁（0~1），0=不清理</n-tooltip></div>
                <div class="f-ctrl">
                  <n-input-number :value="store.stigmataForm.clear_nearby_probability" @update:value="v => store.stigmataForm.clear_nearby_probability = v ?? 0" :min="0" :max="1" :step="0.05" size="medium" :show-button="false" style="width:100%" />
                </div>
              </div>
            </template>
            </div>
          </n-card>

        </div>
      </div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { NCard, NButton, NIcon, NSelect, NInputNumber, NInput, NPopconfirm, NPopover, NTooltip, NSwitch, NDatePicker, useMessage } from 'naive-ui'
import ChevronToggle from '../components/ChevronToggle.vue'
import { Play as PlayIcon, Close as CloseIcon, Add as AddIcon, HelpCircleOutline as HintIcon } from '@vicons/ionicons5'
import { computed, ref, watch } from 'vue'
import { useMockStore, parseSkillElements, type RoutePoint, type RouteAction, type Skill } from '../store/mock'

const store = useMockStore()

// 中文拼音排序器（物品/技能列表统一按拼音排序）
const zhCollator = new Intl.Collator('zh-Hans-CN')

// v-toggle-close：filterable 下拉的收回修复——naive-ui 可搜索下拉展开后，
// 再次点击输入框只保持焦点不收起菜单。处理：mousedown 捕获阶段记录焦点是否在
// 本组件输入框内（焦点在 ≈ 菜单已展开），click 时若原本已展开则 blur 收回。
const vToggleClose = {
  mounted(el: HTMLElement) {
    let wasOpen = false
    el.addEventListener('mousedown', () => {
      const ae = document.activeElement
      wasOpen = !!(ae && el.contains(ae) && ae.tagName === 'INPUT')
    }, true)
    el.addEventListener('click', () => {
      if (wasOpen) {
        const input = el.querySelector('input')
        if (input) input.blur()
        wasOpen = false
      }
    })
  }
}

// 建立 dirty 基线快照（幂等）：dirty 由快照对比得出，改回原样即视为未修改
store.initSnapshot()

// 当前任务类型：决定整页卡片按哪种字段集渲染
const ptype = computed(() => store.activePlanType)
// 右列卡标题：有路线的任务叫路线配置（endless/patrol/stigmata），无路线叫动作配置
const ROUTE_TYPES = new Set(['endless', 'endless_single', 'patrol', 'stigmata', 'personal'])
// 英雄无关任务：不依赖英雄与技能配置，英雄卡只显示说明
const HERO_FREE_TYPES = new Set(['game_count', 'timed_quit'])
// 其他配置可见类型：无任何开放字段的类型整卡不显示（刷装备当前无其他配置项）
const ADV_VISIBLE = new Set(['endless', 'endless_single', 'fishing', 'stigmata', 'wind_dragon', 'game_count', 'timed_quit', 'reputation', 'personal'])
const heroFreeNote = computed(() => ({
  fishing: '钓鱼不依赖英雄与技能配置，角色在岸边自动抛竿收杆即可。',
  game_count: '刷局数不依赖英雄与技能配置，开局挂机到时长即可。',
  timed_quit: '定时退出不依赖英雄与技能配置，到点退出 war3 回 KK 房间。',
  patrol: '巡逻拾荒不依赖英雄与技能配置，按预设路线巡走拾取即可。'
} as Record<string, string>)[ptype.value] ?? '')

// 物品栏提示：基础版全类型常驻；刷装备附加宠物食物说明
const invHint = computed(() =>
  '物品可选，部分路线动作依赖特定物品，缺失时该路线无法使用！'
  + (ptype.value === 'patrol' ? '携带宠物食物可自动喂食，以免逃亡！' : '')
)

// 任务使用说明：各类型一句启动方法+流程要点（非通用说明，随任务类型切换）
const usageText = computed(() => ({
  endless: '创建好自己的密码房后启动。脚本自动开多局刷积分：进房选难度→读档学技能→装配圣痕/神碎/卡牌→刷层到结束层→重置开下一局，循环到达局数。英雄需提前准备好带技能加点的存档。',
  endless_single: '手动开局、读档、学好技能，把英雄走到3点石笋位置后启动。脚本只管局内刷怪循环：按路线走位放技能，逐层刷到结束层。圣痕/神碎/卡牌开局前手动装好。',
  patrol: '英雄在巡逻路线起点附近启动（局内）。按预设路线巡走打怪拾取目标装备，集齐数量后进入仅喂宠物模式挂机。不配英雄技能则全程平A。',
  fishing: '英雄站在鱼点旁、物品栏带好鱼竿启动（局内）。自动抛竿收杆：填充到三角形立刻收竿即成功。',
  stigmata: '英雄在守卫队长附近启动（局内）。自动走路线到圣痕NPC强化圣痕后返回。',
  wind_dragon: '局内开启BOSS后启动。按技能优先级轮询：就绪即放，无技能就绪时按间隔空转，BOSS死亡自动重开。',
  game_count: '创建好自己的密码房后启动。自动开局→选难度→挂机到时长→退局循环，挂满时长才算有效局。',
  timed_quit: '任意时刻可启动。到设定时间自动认领 war3 窗口退出回 KK 房间，执行一次后结束。',
  personal: '英雄在村民杰菲特左侧附近启动（局内）。自动接取全部原子任务→走共享路线同时完成→依次提交计次，循环到达完成次数。注意：别带辉耀等被动AOE。'
} as Record<string, string>)[ptype.value] ?? '')
const routeCardTitle = computed(() => ROUTE_TYPES.has(ptype.value) ? '路线配置' : '动作配置')
// 表单校验：起始层不得大于结束层
const levelError = computed(() =>
  store.form.min_level != null && store.form.max_level != null && store.form.min_level > store.form.max_level
)
// 局内无尽同款层数校验
const levelErrorSingle = computed(() =>
  store.endlessSingleForm.min_level != null && store.endlessSingleForm.max_level != null
  && store.endlessSingleForm.min_level > store.endlessSingleForm.max_level
)
// 物品表按拼音排序（物品栏格子选择器用）
const sortedCatalog = computed(() => [...store.itemCatalog].sort((a, b) => zhCollator.compare(a.name, b.name)))
// 物品栏格子选择器目录：排除拾取——第6格固定拾取不可配置，其他格也不允许放入
const pickerCatalog = computed(() => sortedCatalog.value.filter(i => i.key !== 'pickup'))
// 键位显示顺序：技能动作下拉分组沿用游戏惯例 Q/W/E/R/T
const SKILL_KEY_ORDER = ['Q', 'W', 'E', 'R', 'T', 'A', 'S', 'D', 'F', 'G']
function keyRank(k: string) {
  const i = SKILL_KEY_ORDER.indexOf(k)
  return i === -1 ? 99 : i
}

// 风龙技能列表下拉：当前英雄池全部条目（键位序 + 拼音序），label 带键位徽标前缀
const wdSkillOptions = computed(() =>
  [...(store.heroPools[store.heroKey] ?? [])]
    .sort((a, b) => keyRank(a.key) - keyRank(b.key) || zhCollator.compare(a.desc, b.desc))
    .map(s => ({ label: `${s.key} · ${s.desc}`, value: s.desc }))
)

// ============ 技能格选择 ============
// 固定五格 Q/W/E/R/T：行首徽章永远显示键位字母，行永不禁用。
// 组合英雄（构造师/元素法师）的 W/E/R/T 跨格约束：已选 n 个组合技能时，
// 空格候选只能是 n+1 个元素、且元素激活序严格承接已有链最长 seq 的技能——
// 用户随意从哪行点起，候选自动收敛成无跳跃完整链；改选/清空触发 store 级联清空
const SKILL_SLOT_KEYS = ['Q', 'W', 'E', 'R', 'T'] as const
type SkillSlotKey = typeof SKILL_SLOT_KEYS[number]
const COMBO_SLOT_KEYS = ['W', 'E', 'R', 'T'] as const

function skillOption(s: Skill) {
  return { label: s.desc, value: s.desc }
}
// 格子键位 → 对应元素（最后激活的元素决定落格）
const SLOT_ELEMENT: Record<string, string> = { W: '火', E: '水', R: '土', T: '气' }
// 已有链的元素集合（已选组合技能的元素并集；合法链嵌套，故并集即最长链集合）
function chainElementSet(): Set<string> {
  const set = new Set<string>()
  for (const k of COMBO_SLOT_KEYS) {
    for (const el of parseSkillElements(store.skillKeys[k])) set.add(el)
  }
  return set
}

function slotOptions(key: SkillSlotKey) {
  const pool = store.skills.filter(s => s.key === key)
  let filtered = pool
  // 非组合英雄或 Q 格：池内该键位全部条目，无跨格约束
  if (store.isComboHero && key !== 'Q') {
    // n = 当前已选组合技能数（不含 Q）。
    // 候选规则（集合语义，括号内书写顺序含规范化排列、不能字符串前缀匹配）：
    // level = n+1，且元素集合 = 链集合 + 恰好一个新元素，且新元素正是本格元素
    //（最后激活的必是新元素，技能落入它的格子）
    const n = COMBO_SLOT_KEYS.filter(k => store.skillKeys[k]).length
    if (n >= 4) {
      filtered = []
    } else {
      const chainSet = chainElementSet()
      // 链首元素 = 一级技能的元素：终级技能种类由第一个激活的元素决定（first_element）
      let chainFirst = ''
      for (const k of COMBO_SLOT_KEYS) {
        const entry = store.skills.find(s => s.desc === store.skillKeys[k])
        if (entry?.level === 1) { chainFirst = parseSkillElements(entry.desc)[0] ?? ''; break }
      }
      filtered = pool.filter(s => {
        if (s.level !== n + 1) return false
        const elems = parseSkillElements(s.desc)
        if (elems.length !== n + 1) return false
        for (const el of chainSet) if (!elems.includes(el)) return false
        const added = elems.filter(el => !chainSet.has(el))
        if (chainSet.size === 0) return true  // 第 1 选：任意单元素
        if (!(added.length === 1 && added[0] === SLOT_ELEMENT[key])) return false
        // 终级附加约束：desc 括号首元素（= first_element）必须等于链首元素
        if (s.level === 4 && chainFirst && elems[0] !== chainFirst) return false
        return true
      })
    }
  }
  const opts = filtered.map(skillOption)
  // 防御性并入：当前已选值必须始终出现在选项里（正常不会发生，级联清空已保证链合法）
  const cur = store.skillKeys[key]
  if (cur && !opts.some(o => o.value === cur)) {
    const curEntry = pool.find(s => s.desc === cur)
    if (curEntry) opts.unshift(skillOption(curEntry))
  }
  return opts
}
const typeLabel = computed(() => ({ endless: '多局无尽', endless_single: '局内无尽', patrol: '刷装备', fishing: '钓鱼', stigmata: '圣痕强化', wind_dragon: '圣骑士风龙', game_count: '刷局数', timed_quit: '定时退出', ingame_special: '局内特殊', reputation: '每日声望', personal: '个人成就' }[ptype.value]))

const activePlan = computed(() => {
  for (const g of store.planGroups) {
    const p = g.plans.find(x => x.id === store.activePlanId)
    if (p) return p
  }
  return null
})
const activePlanName = computed(() => activePlan.value?.name ?? '未选择任务')
const activePlanAccount = computed(() => activePlan.value?.account ?? '')
// 标题中的玩家名与侧栏统一：账号专属色
const ownerColor = computed(() => {
  const color = store.accounts.find(a => a.nickname === activePlanAccount.value)?.color
  return color ? { color } : {}
})

// 物品选择器：当前打开的格位（-1 表示未打开）
const advOpen = ref(false)
// 路线/动作配置卡默认折叠（节点多占位大，用户按需展开）
const routeOpen = ref(false)
// 读档代码校验：多局无尽必填且须以 -load 开头（脚本读档依赖）
const loadSaveInvalid = computed(() =>
  ptype.value === 'endless'
  && (!(store.form.load_save ?? '').trim() || !(store.form.load_save ?? '').trim().startsWith('-load'))
)
// 钓鱼鱼竿校验：物品栏必须带鱼竿（无竿无法抛竿）
const fishingRodMissing = computed(() =>
  ptype.value === 'fishing' && !store.invSlots.some(s => s.item === 'fishing_rod')
)
// 退出时间校验：定时退出必填
const quitTimeInvalid = computed(() => ptype.value === 'timed_quit' && store.timedQuitForm.quit_time == null)
// 目标装备校验态：实时检测空名行（驱动红框+内联提示）
const equipInvalid = computed(() => ptype.value === 'patrol' && store.patrolTargets.some(x => !x.name?.trim()))
const message = useMessage()
// 手动保存：成功后顶部弹出提示
function onSave() {
  // 保存底线：硬校验不过不允许保存（实时提示是即时反馈，保存拦截是最后防线）
  if (equipInvalid.value) {
    message.error('目标装备存在未填写装备名的行，请补全或删除后再保存！')
    return
  }
  if (levelError.value || levelErrorSingle.value) {
    message.error('层数范围无效：起始层不能大于结束层！')
    return
  }
  // 路线依赖缺失同样拦截：保存即产生异常配置/必然失败的任务
  if (loadSaveInvalid.value) {
    message.error('读档代码无效：必填且须以 -load 开头！')
    return
  }
  if (quitTimeInvalid.value) {
    message.error('退出时间必填！')
    return
  }
  if (fishingRodMissing.value) {
    message.error('物品栏未携带鱼竿，无法钓鱼！')
    return
  }
  if (routeMissingDeps.value.length) {
    message.error(`路线动作依赖未满足——${routeMissingDeps.value.join('；')}，补齐后才能保存！`, { duration: 6000 })
    return
  }
  store.saveAll()
  message.success('配置已保存')
}
// 启动脚本：有未保存修改时先自动保存再启动（mock：置运行标记）
function onStart() {
  // 启动前同样守校验底线：无效配置不启动也不自动保存
  if (equipInvalid.value) {
    message.error('目标装备存在未填写装备名的行，请补全或删除后再启动！')
    return
  }
  if (levelError.value || levelErrorSingle.value) {
    message.error('层数范围无效：起始层不能大于结束层！')
    return
  }
  if (loadSaveInvalid.value) {
    message.error('读档代码无效：必填且须以 -load 开头！')
    return
  }
  if (quitTimeInvalid.value) {
    message.error('退出时间必填！')
    return
  }
  if (fishingRodMissing.value) {
    message.error('物品栏未携带鱼竿，无法钓鱼！')
    return
  }
  if (routeMissingDeps.value.length) {
    message.error(`路线动作依赖未满足——${routeMissingDeps.value.join('；')}，补齐后才能启动！`, { duration: 6000 })
    return
  }
  if (store.dirty) { store.saveAll(); message.success('配置已自动保存') }
  store.startActive()
}

// 神碎互斥校验接线：激活/吸收同位置互斥，违反即提示不执行
function onToggleShardPos(page: number, pos: number) {
  const err = store.toggleShardPos(page, pos)
  if (err) message.error(err)
}
function onToggleAbsorb(page: number, pos: number) {
  const err = store.toggleAbsorb(page, pos)
  if (err) message.error(err)
}

const pickerSlot = ref(-1)
// 打开/关闭格位选择器；关闭事件只在仍指向本格时生效，
// 避免从一格直接点另一格时旧格的 clickoutside 关闭事件覆盖新格的打开状态
function onPickerToggle(slot: number, v: boolean) {
  if (v) pickerSlot.value = slot
  else if (pickerSlot.value === slot) pickerSlot.value = -1
}
function catalogOf(key: string | null) {
  return store.catalogItem(key)
}
function pickItem(slot: number, key: string | null) {
  if (key) store.setInventoryItem(slot, key)
  else store.clearSlot(slot)
  pickerSlot.value = -1
}

// 神碎 [页,位置] 是否选中 / 是否吸收位
function shardHas(page: number, pos: number) {
  return store.shardPages.use_index.some(([p, q]) => p === page && q === pos)
}
function isAbsorbPos(page: number, pos: number) {
  const ab = store.shardPages.absorb_index
  return ab !== null && ab[0] === page && ab[1] === pos
}
// 卡牌 [行,列] 是否选中
function cardHas(row: number, col: number) {
  return store.cardGrid.use_index.some(([r, c]) => r === row && c === col)
}

// ============ 路线节点卡片流 ============
// patrol 只读预览预设节点；stigmata 暂只读预览真实节点（专用编辑器设计待与用户迭代）；endless 可编辑
const routeReadonly = computed(() => ptype.value === 'stigmata')
// 实时依赖检测：当前路线的物品/技能缺失明细（空=满足），驱动路线卡内联警示
const routeMissingDeps = computed(() => {
  if (!ROUTE_TYPES.has(ptype.value) || routeReadonly.value) return []
  return findMissingDeps(store.routePoints)
})
const routeCardPoints = computed<RoutePoint[]>(() => {
  if (ptype.value === 'stigmata') return store.stigmataRoutePoints
  return store.routePoints
})

// 依赖检测：扫描指定路线点集的物品/技能引用，
// 物品须在物品栏已配置、技能须在五格技能池已选；返回缺失明细（空数组=通过）
function findMissingDeps(points: RoutePoint[]): string[] {
  const missingItems = new Set<string>()
  const missingSkills = new Set<string>()
  for (const pt of points) {
    for (const act of pt.actions) {
      if (act.type === 'item' && act.item) {
        if (!store.invSlots.some(s => s.item === act.item)) missingItems.add(store.catalogItem(act.item)?.name ?? act.item)
      }
      if (act.type === 'skill' && act.skill) {
        if (!store.learnedSkills.some(s => s.desc === act.skill)) missingSkills.add(act.skill)
      }
    }
  }
  const parts: string[] = []
  if (missingItems.size) parts.push(`物品栏缺少：${[...missingItems].join('、')}`)
  if (missingSkills.size) parts.push(`技能池未配置：${[...missingSkills].join('、')}`)
  return parts
}


// 坐标双框输入：单轴更新；两轴皆空即 null（未设置），否则 [x, y]（空轴补 0）
function onPairInput(pt: RoutePoint, field: 'mini_coords' | 'coords', axis: 0 | 1, v: number | null) {
  if (routeReadonly.value) return
  const cur: (number | null)[] = pt[field] ? [pt[field]![0], pt[field]![1]] : [null, null]
  cur[axis] = v
  const val: [number, number] | null =
    cur[0] == null && cur[1] == null ? null : [cur[0] ?? 0, cur[1] ?? 0]
  store.updateRoutePoint(pt.index, { [field]: val } as Partial<RoutePoint>)
}

// ============ 路线卡片拖拽排序（自绘拖拽，弃用 HTML5 DnD） ============
// mousedown 记录起点，位移超阈值才进入拖拽；影像为自绘迷你卡（左实右渐隐），
// 落点按鼠标下卡片的左/右半区决定插前/后；mouseup 提交重排
const dragFromPos = ref<number | null>(null)
const dragOverPos = ref<number | null>(null)
const dropAfter = ref(false)  // 鼠标在目标卡右半区 = 插到它后面

// 拖拽会话状态（非响应式，模板只消费上面三个 ref）
interface DragSession {
  pos: number            // 源卡数组下标
  startX: number
  startY: number
  grabDX: number         // 按下点在原卡内的横向偏移（像素）
  grabDY: number
  cardW: number          // 原卡尺寸（用于把抓取点等比换算到迷你影像上）
  cardH: number
  desc: string
  scene: string
  badge: number
  started: boolean       // 是否已越过 6px 阈值进入拖拽
  ghost: HTMLElement | null
}
let dragSession: DragSession | null = null

// 事件目标落在交互控件内则不启动拖拽，让控件正常工作
function isInteractiveTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  return !!target.closest(
    '.n-input, .n-base-selection, .n-input-number, .pt-del, .pt-insert, .pt-chip-x, .pt-add-action, input, textarea, select, button, .n-button'
  )
}

function onCardMouseDown(pos: number, pt: RoutePoint, e: MouseEvent) {
  if (routeReadonly.value) return
  if (e.button !== 0) return
  if (isInteractiveTarget(e.target)) return
  const card = (e.currentTarget as HTMLElement)
  const rect = card.getBoundingClientRect()
  dragSession = {
    pos,
    startX: e.clientX,
    startY: e.clientY,
    grabDX: e.clientX - rect.left,
    grabDY: e.clientY - rect.top,
    cardW: rect.width,
    cardH: rect.height,
    desc: pt.desc || '',
    scene: sceneName(pt.scene),
    badge: pt.index,
    started: false,
    ghost: null
  }
  window.addEventListener('mousemove', onDragMouseMove)
  window.addEventListener('mouseup', onDragMouseUp)
  document.addEventListener('mouseleave', onDragMouseLeave)
}

// 场景值转显示名（影像用）
function sceneName(scene: string | null): string {
  if (!scene) return ''
  return store.sceneOptions.find(o => o.value === scene)?.label ?? String(scene)
}

// 创建自绘浮动影像：迷你卡，金色序号徽章 + 节点名 + 场景名一行紧凑排列
function createDragGhost(ds: DragSession): HTMLElement {
  const el = document.createElement('div')
  el.className = 'rt-drag-ghost'
  const badge = document.createElement('span')
  badge.className = 'rtg-badge'
  badge.textContent = String(ds.badge)
  const name = document.createElement('span')
  name.className = 'rtg-name'
  name.textContent = ds.desc || `节点${ds.badge}`
  el.appendChild(badge)
  el.appendChild(name)
  if (ds.scene) {
    const sc = document.createElement('span')
    sc.className = 'rtg-scene'
    sc.textContent = ds.scene
    el.appendChild(sc)
  }
  document.body.appendChild(el)
  return el
}

// 影像跟随鼠标：抓取点按原卡/影像尺寸比例换算，保持抓取手感无跳变
function moveDragGhost(ds: DragSession, x: number, y: number) {
  if (!ds.ghost) return
  const gw = ds.ghost.offsetWidth || 200
  const gh = ds.ghost.offsetHeight || 30
  const ax = ds.cardW > 0 ? (ds.grabDX / ds.cardW) * gw : 0
  const ay = ds.cardH > 0 ? (ds.grabDY / ds.cardH) * gh : 0
  ds.ghost.style.left = `${x - ax}px`
  ds.ghost.style.top = `${y - ay}px`
}

// 落点判定：找鼠标下的节点卡及左/右半区，空白区清除指示
function updateDropTarget(ds: DragSession, x: number, y: number) {
  let overPos: number | null = null
  let after = false
  const hit = document.elementFromPoint(x, y)
  const card = hit?.closest?.('.pt-card') as HTMLElement | null
  if (card && card.dataset.pos !== undefined) {
    const pos = Number(card.dataset.pos)
    if (pos !== ds.pos) {
      const rect = card.getBoundingClientRect()
      // 只认确实落在卡片矩形内（closest 可能命中到视觉探出区域外的卡）
      if (x >= rect.left && x <= rect.right && y >= rect.top && y <= rect.bottom) {
        overPos = pos
        after = x > rect.left + rect.width / 2
      }
    }
  }
  // 无效落点不显示指示：插入槽位等于源位置或源后一位时，拖放不会产生任何变化
  // （如相邻卡互拖——把 1 拖到 2 的左侧纯属多余操作）
  if (overPos !== null) {
    const slot = after ? overPos + 1 : overPos
    if (slot === ds.pos || slot === ds.pos + 1) overPos = null
  }
  dragOverPos.value = overPos
  dropAfter.value = after
}

function onDragMouseMove(e: MouseEvent) {
  const ds = dragSession
  if (!ds) return
  // 兜底：按键已松开但没收到 mouseup（窗口外松开），直接按无提交清理；
  // 未进拖拽时同样清理，避免按键已松开后位移越阈值产生幽灵拖拽
  if (!(e.buttons & 1)) {
    endDrag(false)
    return
  }
  if (!ds.started) {
    if (Math.abs(e.clientX - ds.startX) < 6 && Math.abs(e.clientY - ds.startY) < 6) return
    // 越过阈值，正式进入拖拽
    ds.started = true
    dragFromPos.value = ds.pos
    ds.ghost = createDragGhost(ds)
    document.body.classList.add('route-dragging')
  }
  moveDragGhost(ds, e.clientX, e.clientY)
  updateDropTarget(ds, e.clientX, e.clientY)
}

function onDragMouseUp() {
  endDrag(true)
}

// 鼠标离开窗口兜底：只清理不提交（无论是否已进入拖拽，避免监听器泄漏）
function onDragMouseLeave() {
  if (dragSession) endDrag(false)
}

function endDrag(commit: boolean) {
  const ds = dragSession
  window.removeEventListener('mousemove', onDragMouseMove)
  window.removeEventListener('mouseup', onDragMouseUp)
  document.removeEventListener('mouseleave', onDragMouseLeave)
  if (ds?.ghost) {
    ds.ghost.remove()
    ds.ghost = null
  }
  const overPos = dragOverPos.value
  if (ds?.started && commit && overPos !== null && overPos !== ds.pos) {
    // 插入槽位：before = pos，after = pos+1；源在槽位之前时移除后槽位前移一位
    const from = ds.pos
    const slot = dropAfter.value ? overPos + 1 : overPos
    if (slot !== from && slot !== from + 1) {
      store.moveRoutePoint(from, from < slot ? slot - 1 : slot)
    }
  }
  dragSession = null
  dragFromPos.value = null
  dragOverPos.value = null
  document.body.classList.remove('route-dragging')
}

// 动作 chip 文案：只显示名称，类型靠分色区分。
// 对齐真实动作结构：skill=desc / item=物品名（key 经查表转换）/ msg=content
function actionLabel(act: RouteAction): string {
  if (act.type === 'skill') return act.skill ?? ''
  if (act.type === 'item') {
    const name = store.itemCatalog.find(i => i.key === act.item)?.name ?? act.item ?? ''
    // 动态显示该物品在物品栏配置所在格子的快捷键——脚本运行时即按此键
    const slot = store.invSlots.find(s => s.item === act.item)?.slot
    return slot != null ? `${name}（按${slot + 1}）` : name
  }
  return act.content ?? ''
}
// 动作 chip 悬浮提示：目标坐标（技能 target_coords / 物品 coords）；物品附快捷键来源说明
function actionTitle(act: RouteAction): string {
  const c = act.type === 'skill' ? act.target_coords : act.type === 'item' ? act.coords : null
  const parts: string[] = []
  if (c) parts.push(`目标坐标 ${c[0]}, ${c[1]}`)
  if (act.type === 'item' && act.item) {
    const slot = store.invSlots.find(s => s.item === act.item)?.slot
    parts.push(slot != null ? `物品在 ${slot + 1} 号格，运行时按快捷键 ${slot + 1}` : '物品未在物品栏配置，运行时无法使用')
  }
  return parts.join('；')
}

// 加动作 popover：类型决定动态字段；一次只开一个（记录节点编号）
const actionPopFor = ref<number | null>(null)
const actionType = ref<'skill' | 'item' | 'msg'>('skill')
const actionName = ref<string | null>(null)
const actionTargetX = ref<number | null>(null)
const actionTargetY = ref<number | null>(null)
const actionTypeOptions = [
  { label: '技能', value: 'skill' },
  { label: '物品', value: 'item' },
  { label: '消息', value: 'msg' }
]
// 动作技能下拉：只列出链上已学习技能（Q + 最多 4 个元素技能），仍按键位分组。
// 全池 41 条是"能学什么"，动作只能用"实际带了什么"
const skillNameOptions = computed(() => {
  // 被动技能不提供选择：动作是主动施放语义，被动不可施放
  const groups = new Map<string, Skill[]>()
  for (const s of store.learnedSkills) {
    if (s.target_type === 'passive') continue
    if (!groups.has(s.key)) groups.set(s.key, [])
    groups.get(s.key)!.push(s)
  }
  return [...groups.entries()]
    .sort(([a], [b]) => keyRank(a) - keyRank(b))
    .map(([key, skills]) => ({
      type: 'group' as const,
      label: key,
      key: `g-${key}`,
      children: skills.map(s => ({ label: s.desc, value: s.desc }))
    }))
})
// 物品选项：value = item key（UI 内部标识，真实配置为 item_id/物品名），label = 名称（拼音排序）
const itemNameOptions = computed(() =>
  sortedCatalog.value.map(it => ({ label: it.name, value: it.key }))
)
// 类型切换时清空已选名称，避免技能名残留到物品字段
watch(actionType, () => { actionName.value = null })
// 选中的技能/物品是否需要落点坐标（技能 target_type / 物品跳刀类）
const actionNeedTarget = computed(() => {
  if (!actionName.value) return false
  if (actionType.value === 'skill') {
    return store.skills.find(s => s.desc === actionName.value)?.needTarget ?? false
  }
  if (actionType.value === 'item') {
    return store.itemCatalog.find(i => i.key === actionName.value)?.needTarget ?? false
  }
  return false
})
// 名称变化时清空坐标，避免残留到不需要落点的动作
watch(actionName, () => { actionTargetX.value = null; actionTargetY.value = null })
// 确定按钮校验：技能/物品必须已选，消息必须有文本；需要落点时 x/y 必填
const actionValid = computed(() => {
  if (actionType.value === 'msg') return !!(actionName.value && String(actionName.value).trim())
  if (!actionName.value) return false
  if (actionNeedTarget.value) return actionTargetX.value != null && actionTargetY.value != null
  return true
})
function resetActionForm() {
  actionName.value = null
  actionTargetX.value = null
  actionTargetY.value = null
}
function onActionPopToggle(index: number, v: boolean) {
  if (v) {
    resetActionForm()
    actionPopFor.value = index
  } else if (actionPopFor.value === index) {
    actionPopFor.value = null
  }
}
// 确认加动作：产出真实 TOML 动作结构——
// skill: {type, skill, key?, target_coords?}；item: {type, item, coords?}；msg: {type, content}
function confirmAddAction(index: number) {
  if (!actionValid.value || actionName.value == null) return
  const hasTarget = actionTargetX.value != null || actionTargetY.value != null
  const target: [number, number] = [actionTargetX.value ?? 0, actionTargetY.value ?? 0]
  let action: RouteAction
  if (actionType.value === 'skill') {
    const entry = store.learnedSkills.find(s => s.desc === actionName.value)
    action = {
      type: 'skill',
      skill: String(actionName.value),
      ...(entry ? { key: entry.key } : {}),
      ...(hasTarget ? { target_coords: target } : {})
    }
  } else if (actionType.value === 'item') {
    action = {
      type: 'item',
      item: String(actionName.value),
      ...(hasTarget ? { coords: target } : {})
    }
  } else {
    action = { type: 'msg', content: String(actionName.value).trim() }
  }
  store.addPointAction(index, action)
  resetActionForm()
  actionPopFor.value = null
}
</script>

<style scoped>
.page-plan { height: 100%; display: flex; flex-direction: column; }
.main-inner {
  flex: 1; display: flex; flex-direction: column; min-height: 0;
  width: 100%;
  padding: 16px 10px 20px;
}
.main-head { margin-bottom: 0; }

.cards-scroll { flex: 1; min-height: 0; overflow-y: auto; padding-top: 14px; }
/* 卡片网格：基础/高级各半宽铺满第一行，英雄/路线各自整行；卡片高度由内容决定 */
/* 左右两列独立布局：左列=基础/高级/英雄纵向堆叠（自然高度），右列=路线通长。
   不用 grid 跨行——跨行会把路线高度分摊拉高左列卡片 */
.cards { display: flex; flex-wrap: wrap; gap: 16px; align-items: flex-start; }
/* col-left 解除容器语义：常用/英雄/其他三卡直接参与 .cards 横向自适应环绕 */
.col-left { display: contents; }
.card-basic { flex: 1 1 360px; min-width: 0; }
.card-hero { flex: 0 1 auto; min-width: 0; }  /* 宽度自适应内容——五张小卡横向排开需要多宽就多宽 */
.card-adv { flex: 1 1 100%; min-width: 0; }  /* 位于页面最末独占整行，展开后参数网格吃全宽 */
.card-route { flex: 1 1 100%; min-width: 0; }  /* 独占整行，不与常用/英雄/其他同行 */
/* 高级配置：可折叠标题 + 展开后双列网格利用横向空间 */
.adv-title { cursor: pointer; user-select: none; display: flex; align-items: center; gap: 6px; width: 100%; }
.adv-arrow { font-size: 12px; color: #8a8478; transition: transform .18s; margin-left: 8px; }
.adv-arrow.open { transform: rotate(90deg); }
.adv-title:hover .adv-arrow { color: #c8a45c; }
.adv-body { display: grid; grid-template-columns: repeat(auto-fill, 310px); column-gap: 28px; justify-content: start; }

/* 窄屏由 flex-wrap 自然折行为单列，无需媒体查询 */

/* n-card 保持纵向结构；宽度由上面的具体卡片类控制 */
.gb-card { display: flex; flex-direction: column; }
.gb-card :deep(.n-card__content) { flex: 1; }

/* 任务配置表单网格：按卡片宽度自动列数，列宽弹性铺满 */
.form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, 276px);
  justify-content: start;
  column-gap: 24px;
}
.grid-cell {
  display: flex; align-items: center; gap: 12px; position: relative;
  min-height: 40px; padding: 3px 0;
  border-bottom: 1px solid rgba(255,255,255,.05);
}
.grid-cell:nth-last-child(-n+2) { border-bottom: none; }
.g-label {
  flex: none; width: 84px; font-size: 13px; color: #eae6dc;
  display: flex; align-items: center; gap: 6px; white-space: nowrap;
}
.g-ctrl { width: 150px; flex: none; position: relative; }
/* 层数范围：两个数字框加短横线 */
.level-range { display: flex; align-items: center; gap: 6px; width: 150px; }

.level-range :deep(.n-input-number) { flex: 1 1 0; min-width: 0; }
.level-dash { color: #7a7468; font-size: 13px; }
/* 表单校验：非法输入红框 + 行内错误提示 */
.input-invalid :deep(.n-input__input-el),
.input-invalid :deep(.n-input-wrapper) { border-color: rgba(224,106,106,.7) !important; }
.input-invalid { --n-border: 1px solid rgba(224,106,106,.7) !important; --n-border-hover: 1px solid rgba(224,106,106,.9) !important; --n-border-focus: 1px solid rgba(224,106,106,.9) !important; }
.level-range { position: relative; }


/* 页头次级按钮：naive 默认 transparent 底在深色主题下发飘，给实色底+清晰边框 */
.hd-btn {
  --n-color: rgba(255,255,255,.055) !important;
  --n-color-hover: rgba(255,255,255,.1) !important;
  --n-color-pressed: rgba(255,255,255,.07) !important;
  --n-border: 1px solid rgba(255,255,255,.18) !important;
  --n-border-hover: 1px solid rgba(255,255,255,.32) !important;
  --n-text-color: rgba(234,230,220,.92) !important;
  --n-text-color-hover: #fff !important;
}
.hd-danger {
  --n-text-color: #e08585 !important;
  --n-text-color-hover: #ff9d9d !important;
  --n-border-hover: 1px solid rgba(224,106,106,.5) !important;
}
.sub-hint { font-size: 11px; font-weight: 400; color: #7a7468; margin-left: 8px; }


/* 英雄卡内部：五个小节各一张内嵌小卡片，两行等高拉伸、弹性铺满整行 */
.hero-row { display: flex; flex-wrap: wrap; gap: 14px; align-items: stretch; }
.hero-row + .hero-row { margin-top: 14px; }
.sub-card {
  min-width: 0;
  background: rgba(255,255,255,.028);
  border: 1px solid rgba(255,255,255,.07);
  border-radius: 8px;
  padding: 10px 14px 12px;
}
.sub-title {
  font-size: 13px; color: #b8bfca; letter-spacing: .3px; font-weight: 600;
  display: flex; align-items: center; gap: 8px;
  margin-bottom: 10px;
}
.inv-card { flex: 0 0 auto; }  /* 宽度随内容——内部矩阵/网格均为紧凑固定格，拉伸只会留空 */
/* 技能池弹性占满上排剩余宽度（下拉本身限宽 320px，见 .chain-select） */
.skill-card-block { flex: 0 0 auto; }  /* 宽度随内容——内部矩阵/网格均为紧凑固定格，拉伸只会留空 */
/* 下排三件一排：圣痕较窄比例，神碎/卡牌弹性拉伸铺满 */
.stig-card { flex: 0 0 auto; }  /* 宽度随内容——内部矩阵/网格均为紧凑固定格，拉伸只会留空 */
.shard-card { flex: 0 0 auto; }  /* 宽度随内容——内部矩阵/网格均为紧凑固定格，拉伸只会留空 */
.card-card { flex: 0 0 auto; }  /* 宽度随内容——内部矩阵/网格均为紧凑固定格，拉伸只会留空 */
/* patrol 目标装备小标题（沿用原节标题样式） */
.sec-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; height: 20px; margin-bottom: 8px; }
.sec-title { font-size: 13px; color: #b8bfca; letter-spacing: .3px; font-weight: 600; }

/* 物品栏：2列×3行网格（对齐游戏内布局：1/2 首行、3/4 次行、5/6 末行） */
.inv-grid {
  display: grid; grid-template-columns: repeat(2, 56px); gap: 8px 10px;
  padding: 2px 0 0; width: max-content;
}
.slot { width: 56px; text-align: center; cursor: pointer; }
.slot-box {
  width: 56px; height: 56px; border-radius: 9px;
  display: flex; align-items: center; justify-content: center;
  font-size: 19px; font-weight: 700;
  border: 1px solid rgba(255,255,255,.09);
  transition: all .15s; position: relative;
}
.slot:hover .slot-box { transform: translateY(-2px); border-color: rgba(255,255,255,.2); filter: brightness(1.12); }
.slot-name {
  font-size: 10.5px; color: #b0a99c; margin-top: 4px; line-height: 1.3;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.slot-key { position: absolute; top: 3px; left: 5px; font-size: 9.5px; color: rgba(255,255,255,.45); font-weight: 600; }
.slot.empty .slot-box {
  background: transparent; border: 1.5px dashed rgba(255,255,255,.16);
  color: #7a7468;
}
.slot-plus { font-size: 20px; font-weight: 400; opacity: .7; }
.slot.empty:hover .slot-box { border-color: rgba(232,163,61,.35); color: #e8a33d; }
/* 第6格（拾取）固定不可配置：视觉弱化、无点击反馈 */
.slot.fixed { cursor: default; opacity: .45; }
.slot.fixed .slot-box { border-style: dashed; border-color: rgba(255,255,255,.14); }
.slot.fixed:hover .slot-box { transform: none; border-color: rgba(255,255,255,.14); filter: none; }

/* 物品选择器（popover 内） */
.picker { display: flex; flex-direction: column; gap: 1px; min-width: 200px; max-height: 320px; overflow-y: auto; }
.picker-item {
  display: flex; align-items: center; gap: 9px; padding: 5px 8px;
  border-radius: 5px; cursor: pointer; font-size: 12px; color: #eae6dc;
}
.picker-item:hover { background: rgba(255,255,255,.07); }
.picker-item.active { background: rgba(232,163,61,.14); }
.picker-swatch {
  width: 20px; height: 20px; border-radius: 4px; flex: none;
  display: flex; align-items: center; justify-content: center;
  font-size: 11px; font-weight: 700;
  border: 1px solid rgba(255,255,255,.1);
}
.picker-clear {
  margin-top: 5px; padding-top: 8px; border-top: 1px solid rgba(255,255,255,.08);
  border-radius: 0 0 5px 5px; justify-content: center; color: #b0a99c;
}
.picker-clear:hover { color: #e06a6a; }

/* 圣痕：纵向行单选，选中行金色描边/微金底；固定约 280px 的紧凑行宽 */
.stig-rows { display: flex; flex-direction: column; gap: 20px; width: 280px; max-width: 100%; }
.stig-row {
  height: 34px; border-radius: 6px; padding: 0 12px;
  border: 1px solid rgba(255,255,255,.12); background: rgba(255,255,255,.04);
  display: flex; align-items: center;
  font-size: 12.5px; font-weight: 600; color: #b8bfca;
  cursor: pointer; transition: all .12s; user-select: none;
}
.stig-row:hover { border-color: rgba(255,255,255,.3); filter: brightness(1.2); }
.stig-row.on {
  border-color: #e8a33d; color: #e8a33d;
  background: rgba(232,163,61,.13);
  box-shadow: 0 0 0 1px rgba(232,163,61,.35);
}

/* 神碎：3 页并排，每页 4 个长条位置，条右端迷你吸收开关（全矩阵单选） */
.shard-matrix { display: flex; gap: 18px; width: max-content; max-width: 100%; }
.shard-page { flex: 0 0 auto; }
.shard-page-label { font-size: 12px; color: #7a7468; text-align: center; margin-bottom: 6px; white-space: nowrap; }
.shard-col { display: flex; flex-direction: column; gap: 14px; }
.shard-bar {
  height: 32px; border-radius: 5px; padding: 0 8px 0 12px;
  border: 1px solid rgba(255,255,255,.12); background: rgba(255,255,255,.04);
  display: flex; align-items: center; justify-content: space-between; gap: 6px;
  cursor: pointer; transition: all .12s; user-select: none;
}
.shard-bar:hover { border-color: rgba(255,255,255,.3); filter: brightness(1.2); }
.shard-bar.on { background: rgba(232,163,61,.4); border-color: #e8a33d; }
.shard-bar-label { font-size: 12.5px; color: #b8bfca; white-space: nowrap; }
.shard-bar.on .shard-bar-label { color: #f0e8d8; }
.shard-absorb {
  display: flex; align-items: center; gap: 4px; flex: none;
  padding: 1px 3px; border-radius: 4px;
}
.shard-absorb:hover { background: rgba(0,0,0,.25); }
.absorb-text { font-size: 11px; color: #7a7468; }
.shard-absorb.on .absorb-text { color: #e8a33d; }
/* 迷你开关：自制小尺寸 pill（naive 开关最小号也偏大） */
.mini-switch {
  width: 20px; height: 12px; border-radius: 6px; flex: none;
  background: rgba(255,255,255,.14);
  position: relative; transition: background .12s;
}
.mini-switch.on { background: #e8a33d; }
.mini-knob {
  position: absolute; top: 1.5px; left: 1.5px;
  width: 9px; height: 9px; border-radius: 50%;
  background: #eae6dc; transition: left .12s;
}
.mini-switch.on .mini-knob { left: 9.5px; }

/* 卡牌：5行×7列矩阵 */
.card-matrix { display: grid; grid-template-columns: repeat(7, 40px); gap: 9px; width: max-content; }
.card-cell {
  width: 40px; height: 30px; border-radius: 5px;
  border: 1px solid rgba(255,255,255,.12); background: rgba(255,255,255,.04);
  cursor: pointer; transition: all .12s;
}
.card-cell:hover { border-color: rgba(255,255,255,.3); filter: brightness(1.3); }
.card-cell.on { background: rgba(232,163,61,.55); border-color: #e8a33d; }

/* 技能池：固定五行 Q/W/E/R/T，行首徽章为键位字母 */
.skill-chain-list { display: flex; flex-direction: column; gap: 14px; }
.chain-row {
  display: grid; grid-template-columns: 28px minmax(0, 1fr);
  align-items: center; gap: 8px; min-height: 34px;
}

.key-badge {
  width: 28px; height: 22px; border-radius: 4px;
  display: inline-flex; align-items: center; justify-content: center;
  flex: none; font-size: 11px; font-weight: 700; color: #e8a33d;
  border: 1px solid rgba(232,163,61,.48);
  background: rgba(232,163,61,.09);
  box-sizing: border-box;
}
.chain-select { width: 320px; max-width: 100%; min-width: 0; }

/* 学习顺序节点串（行·列 紧凑记法） */
.seq-row { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; padding: 8px 0 2px; }

/* patrol：目标装备清单 */
.equip-section { margin-top: 12px; padding-top: 12px; border-top: 1px solid rgba(255,255,255,.05); }
.equip-row { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.equip-name { flex: 0 1 320px; min-width: 0; }
.equip-count { width: 90px; flex: none; }
.equip-del { flex: none; }
.equip-add { margin-top: 2px; }

/* fishing：英雄卡整卡说明 */
.fishing-hero-note {
  font-size: 13px; color: #b0a99c; line-height: 1.8;
  padding: 10px 0;
}

/* patrol：路线预设下拉行 */
.route-scheme-row { margin-bottom: 12px; padding-bottom: 12px; border-bottom: 1px solid rgba(255,255,255,.05); }
.route-scheme-ctrl { width: 200px; flex: none; }
.seq-label { font-size: 12px; color: #7a7468; font-weight: 600; letter-spacing: .5px; margin-right: 4px; }
.seq-node {
  font-size: 11px; color: #b0a99c; font-family: Consolas, monospace;
  background: rgba(255,255,255,.06);
  border: 1px solid rgba(255,255,255,.05);
  height: 22px; line-height: 20px; padding: 0 7px; border-radius: 5px; white-space: nowrap;
}
.seq-arrow { color: rgba(122,116,104,.7); font-size: 10px; }

/* 路线卡：节点卡片流，按容器宽度自动列数（每卡最小约 270px）；留出凸出按钮的空间 */
.pt-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 22px 24px;
  padding: 12px 12px 6px;
}
/* 节点小卡：深色内嵌卡，风格与英雄卡 sub-card 一致；hover 上浮+边框提亮（对齐物品栏格子反馈） */
.pt-card {
  min-width: 0; position: relative;
  background: rgba(255,255,255,.028);
  border: 1px solid rgba(255,255,255,.07);
  border-radius: 8px;
  padding: 10px 12px 12px;
  display: flex; flex-direction: column; gap: 8px;
  transition: transform .15s, border-color .15s, box-shadow .15s;
}
.pt-card:hover {
  transform: translateY(-2px);
  border-color: rgba(232,163,61,.3);
  box-shadow: 0 6px 16px rgba(0,0,0,.32);
}
/* 可拖拽卡片常态抓手光标，拖拽中抓紧 */
.pt-card:not(.readonly) { cursor: grab; }
.pt-card:not(.readonly) :is(input, .n-input, .n-base-selection, textarea) { cursor: text; }
.pt-card:not(.readonly) .n-base-selection { cursor: pointer; }
/* 拖拽中：原卡压暗到 0.3 + 抓紧光标；落点卡金色实线高亮 + 微金底 + 轻微放大 */
/* 拖拽源卡：不是简单压暗（深色主题下等于隐形），改为虚线占位轮廓 */
.pt-card.dragging {
  opacity: .45; cursor: grabbing;
  border: 1.5px dashed rgba(232,163,61,.55);
  background: rgba(232,163,61,.04);
}
/* 落点指示：按鼠标半区在目标卡左/右缘显示金色插入条（不是整卡高亮，插入位置更明确） */
.pt-card.drop-before, .pt-card.drop-after {
  background: rgba(232,163,61,.05);
  border-color: rgba(232,163,61,.35);
}
.pt-card.drop-before { box-shadow: inset 4px 0 0 #e8a33d, 0 6px 16px rgba(0,0,0,.32); }
.pt-card.drop-after { box-shadow: inset -4px 0 0 #e8a33d, 0 6px 16px rgba(0,0,0,.32); }
/* 头部行：金色序号徽章 + 节点名输入 */
.pt-head { display: flex; align-items: center; gap: 8px; }
.pt-badge {
  width: 22px; height: 22px; border-radius: 50%; flex: none;
  background: #e8a33d; color: #1a1611;
  font-size: 12px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
}
.pt-desc { flex: 1; min-width: 0; }
/* 删除：20px 圆形小按钮，半透明深色底 + CSS 绘制灰白 ×，右上角对角半探出卡外；
   初始 scale(.6)+透明，hover 卡片时弹性浮现；hover 自身变红底白字放大 */
.pt-del {
  position: absolute; top: -10px; right: -10px; z-index: 3;
  width: 24px; height: 24px; border-radius: 50%;
  /* 深色主题下要"浮"在卡片之上：实色底 + 亮描边，不用半透明黑（会融进卡片） */
  background: #2c2721;
  border: 1px solid rgba(255,255,255,.28);
  box-sizing: border-box;
  cursor: pointer;
  opacity: 0; transform: scale(.6);
  transition: transform .18s cubic-bezier(.34,1.56,.64,1), opacity .18s, background .12s;
  box-shadow: 0 2px 8px rgba(0,0,0,.6);
  pointer-events: none;
}
/* CSS 绘制细 ×：两根旋转细条 */
.pt-del::before, .pt-del::after {
  content: ''; position: absolute; top: 50%; left: 50%;
  width: 11px; height: 1.8px; border-radius: 1px;
  background: rgba(255,255,255,.9);
  transition: background .12s;
}
.pt-del::before { transform: translate(-50%,-50%) rotate(45deg); }
.pt-del::after { transform: translate(-50%,-50%) rotate(-45deg); }
.pt-card:hover .pt-del { opacity: 1; transform: scale(1); pointer-events: auto; }
/* 注意优先级：必须高于 .pt-card:hover .pt-del，否则旋转永远被 scale(1) 覆盖 */
.pt-card:hover .pt-del:hover {
  background: #d84e4e; transform: scale(1.1) rotate(180deg);
  transition: transform .3s cubic-bezier(.34,1.3,.64,1), background .12s;
}
.pt-del:hover::before, .pt-del:hover::after { background: #fff; }
/* 左/右缘中点插入按钮：金色小圆 +，贴紧卡片边缘（仅微探出），
   仅直接 hover 本卡片时浮现；未浮现时不可点击，绝不覆盖相邻卡点击区域 */
.pt-insert {
  position: absolute; top: 50%; z-index: 3;
  width: 20px; height: 20px; border-radius: 50%;
  background: #e8a33d;
  cursor: pointer; opacity: 0; transition: opacity .15s, transform .12s;
  box-shadow: 0 2px 6px rgba(0,0,0,.45);
  user-select: none;
  pointer-events: none;
}
/* CSS 绘制 + 号：两根居中细条，保证绝对居中（字符 + 受字体影响会偏） */
.pt-insert::before, .pt-insert::after {
  content: ''; position: absolute; top: 50%; left: 50%;
  width: 10px; height: 2px; border-radius: 1px;
  background: #1a1611;
  transform: translate(-50%, -50%);
}
.pt-insert::after { transform: translate(-50%, -50%) rotate(90deg); }
.pt-insert-l { left: -7px; transform: translateY(-50%); }
.pt-insert-r { right: -7px; transform: translateY(-50%); }
.pt-card:hover .pt-insert { opacity: 1; pointer-events: auto; }
.pt-insert:hover { transform: translateY(-50%) scale(1.15); }
/* 行布局与小标签 */
.pt-row { display: flex; gap: 8px; }
.pt-field { display: flex; align-items: center; gap: 6px; flex: 1; min-width: 0; }
.pt-field-grow { flex: 1.4; }
.pt-field-time { flex: 0.8; }
.pt-flabel { flex: none; font-size: 11px; color: #7a7468; white-space: nowrap; }
/* 必填红星 */
.req-star { color: #e06a6a; margin-left: 1px; }
/* 坐标双框统一规格：小地图/窗口两组每个数字框固定同宽（68px），x/y 等宽；
   卡片过窄时两组自动折行，绝不挤压变形或溢出 */
.pt-coords { flex-wrap: wrap; row-gap: 6px; }
.pt-coords .pt-field { flex: 1 1 170px; }
.pt-coords .n-input-number { width: 68px; flex: none; }
/* 非法坐标红框提示 */
.pt-err {
  --n-border: 1px solid #e06a6a !important;
  --n-border-hover: 1px solid #e06a6a !important;
  --n-border-focus: 1px solid #e06a6a !important;
  --n-box-shadow-focus: 0 0 0 2px rgba(224,106,106,.22) !important;
}
/* 动作区：chips 用 → 串联执行顺序，类型分色 */
.pt-actions { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; min-height: 24px; }
.pt-chip {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 11px; color: #c4a5e8;
  background: rgba(165,120,225,.13);
  border: 1px solid rgba(165,120,225,.28);
  border-radius: 4px; padding: 1px 4px 1px 8px; line-height: 18px;
  white-space: nowrap;
}
.pt-chip.chip-item { background: rgba(110,180,120,.13); color: #8ec88e; border-color: rgba(110,180,120,.28); }
.pt-chip.chip-msg { background: rgba(255,255,255,.09); color: #e8e2d4; border-color: rgba(255,255,255,.22); }
.pt-chip-x {
  cursor: pointer; color: rgba(255,255,255,.45); font-size: 13px;
  padding: 0 3px; border-radius: 3px; line-height: 14px;
}
.pt-chip-x:hover { color: #e06a6a; background: rgba(224,106,106,.12); }
.pt-arrow { color: rgba(232,163,61,.55); font-size: 11px; flex: none; }
.pt-noaction { font-size: 11px; color: #7a7468; }
.pt-add-action {
  flex: none; font-size: 11px; color: #b0a99c; cursor: pointer;
  border: 1px dashed rgba(255,255,255,.18); border-radius: 4px;
  padding: 1px 8px; line-height: 18px; user-select: none;
}
.pt-add-action:hover { color: #e8a33d; border-color: rgba(232,163,61,.4); }
/* patrol 只读：整体压暗一点，无编辑 affordance */
.pt-card.readonly .pt-badge { opacity: .75; }
/* 只读预览：隐藏编辑控件行，仅保留紧凑文本 */
.pt-card.readonly .pt-row,
.pt-card.readonly .pt-actions,
.pt-card.readonly .pt-add-action { display: none; }
.pt-card.readonly { cursor: default; }
.pt-ro-desc { font-size: 13px; font-weight: 600; color: #e3dfd5; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pt-ro-line { font-size: 12px; color: #9a958a; margin-top: 6px; line-height: 1.4; }
/* 末尾虚线添加卡片 */
.pt-add-card {
  min-height: 120px;
  border: 1.5px dashed rgba(255,255,255,.16);
  border-radius: 8px;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px;
  color: #7a7468; cursor: pointer; transition: all .15s; user-select: none;
}
.pt-add-card:hover { border-color: rgba(232,163,61,.45); color: #e8a33d; background: rgba(232,163,61,.05); }
.pt-add-plus { font-size: 24px; font-weight: 300; line-height: 1; }
.pt-add-text { font-size: 12px; }
/* 加动作 popover */
.pe-pop { display: flex; flex-direction: column; gap: 8px; width: 200px; }
/* 动作目标坐标双框行 */
.pe-target { display: flex; align-items: center; gap: 6px; }
.pe-target .n-input-number { flex: 1; min-width: 0; }
/* 输入框内嵌单位（秒）：右端灰色小字 */
.unit-suffix { font-size: 11px; color: #7a7468; }
/* 页头保存按钮：未保存红点与提示 */
.save-btn { position: relative; }
.dirty-dot {
  position: absolute; top: -3px; right: -3px;
  width: 8px; height: 8px; border-radius: 50%;
  background: #e06a6a;
  box-shadow: 0 0 0 2px rgba(26,22,17,.9);
}
.save-wrap { display: flex; align-items: center; flex: none; }
.dirty-hint {
  font-size: 12px; color: #e06a6a; white-space: nowrap; margin-left: 6px; align-self: center;
}
</style>

<!-- 自绘拖拽影像与拖拽态全局样式：影像挂载在 body 下，scoped 样式不可达，必须用全局块 -->
<style>
/* 拖拽中：全程抓紧手型 + 禁用文本选择（自绘影像下光标完全受控） */
body.route-dragging { user-select: none; }
body.route-dragging, body.route-dragging * { cursor: grabbing !important; }
/* 自绘拖拽迷你卡：左侧实体清晰（实色底+金框），右侧 1/3 mask 渐隐到透明 */
.rt-drag-ghost {
  position: fixed; z-index: 9999; pointer-events: none;
  width: 200px; box-sizing: border-box;
  display: flex; align-items: center; gap: 7px;
  padding: 7px 12px;
  background: #2e2720;
  border: 1px solid rgba(232,163,61,.55);
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(0,0,0,.55);
  cursor: grabbing;
  -webkit-mask-image: linear-gradient(to right, #000 0%, #000 62%, transparent 96%);
  mask-image: linear-gradient(to right, #000 0%, #000 62%, transparent 96%);
}
.rt-drag-ghost .rtg-badge {
  width: 20px; height: 20px; border-radius: 50%; flex: none;
  background: #e8a33d; color: #1a1611;
  font-size: 11px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
}
.rt-drag-ghost .rtg-name {
  font-size: 12px; font-weight: 600; color: #e8e2d4;
  white-space: nowrap; flex: none;
}
.rt-drag-ghost .rtg-scene {
  font-size: 11px; color: #9a9284; white-space: nowrap; flex: none;
}
</style>
