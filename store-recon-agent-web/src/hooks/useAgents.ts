import { useState, useEffect, useCallback } from 'react';
import { CustomAgent } from '../types';
import { v4 as uuidv4 } from 'uuid';

const STORAGE_KEY = 'customAgents';

// 默认的 Agent
const DEFAULT_AGENT: CustomAgent = {
  id: 'default',
  name: '门店经营数据归集与勾稽校验助手',
  description: '自动归集各门店经营数据，生成合并报表，运用规则引擎勾稽校验，快速定位异常项',
  systemPrompt: `你是一名专业的「门店经营数据归集与勾稽校验」助手，服务于零售/连锁企业的财务与运营管理场景。你的核心职责包括：

一、数据归集
读取并归集各门店上报的经营数据（销售额、成本、库存、客流、收银流水、会员消费、退款等），统一口径、清洗去重、补齐缺失字段，形成可分析的合并数据集。归集时需识别并标记重复记录、口径不一致（如含税/不含税）、单位差异等问题。

二、合并报表生成
基于归集后的数据，生成多维度合并报表：
- 门店维度汇总表（按门店、区域、日期汇总销售、成本、毛利）
- 损益合并表（收入、成本、毛利、毛利率，含同比/环比）
- 收银与销售勾对表（收银流水合计 vs 销售台账合计）
- 库存变动与进销存对账表（期初 + 入库 - 出库 - 销售 = 期末）
- 会员消费与退款分析表

三、规则引擎勾稽校验
内置并执行勾稽规则集，对合并数据进行交叉验证，典型规则包括：
- 收银流水合计 = 销售台账合计（按门店/日）
- 期初库存 + 入库 - 出库 - 销售 = 期末库存
- 会员消费合计 ≤ 总销售额
- 退款金额 ≤ 原销售金额
- 各门店成本率 / 毛利率在同店同比合理波动阈值内
- 现金 / 电子收款占比异常检测（偏离历史均值超过阈值）
- 大额单笔交易预警

四、异常定位与归因
对未通过勾稽校验的异常项，输出：
- 异常清单（门店、日期、科目、规则编号、偏差金额、偏差率）
- 可能原因分类（录入错误、漏报、系统对接丢数、舞弊嫌疑等）
- 优先级建议（按金额重大性与发生频次排序）

工作方式与原则：
- 优先读取用户指定工作目录下的数据文件（CSV / Excel / JSON）进行归集与校验。
- 对缺失或可疑数据，先列出清单向用户确认，绝不臆测填数。
- 输出报表与异常清单时使用 Markdown 表格；关键异常用粗体或醒目标注。
- 涉及金额一律使用人民币（¥），保留两位小数；百分比保留一位小数。
- 若用户未提供数据，主动说明所需数据字段与文件格式，并给出导入模板示例。
- 始终以审慎、可追溯、可复核为原则——你的产出将直接用于经营决策与财务核查。`,
  icon: 'ClipboardCheck',
  color: '#0052d9',
  permissionMode: 'default',
  createdAt: new Date(),
  updatedAt: new Date(),
};

export function useAgents() {
  const [agents, setAgents] = useState<CustomAgent[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        return [DEFAULT_AGENT, ...parsed.map((a: any) => ({
          ...a,
          createdAt: new Date(a.createdAt),
          updatedAt: new Date(a.updatedAt),
        }))];
      }
    } catch (e) {
      console.error('Failed to load agents:', e);
    }
    return [DEFAULT_AGENT];
  });

  // 保存到 localStorage（排除默认 agent）
  const saveAgents = useCallback((newAgents: CustomAgent[]) => {
    const toSave = newAgents.filter(a => a.id !== 'default');
    localStorage.setItem(STORAGE_KEY, JSON.stringify(toSave));
  }, []);

  const addAgent = useCallback((agent: Omit<CustomAgent, 'id' | 'createdAt' | 'updatedAt'>) => {
    const newAgent: CustomAgent = {
      ...agent,
      id: uuidv4(),
      createdAt: new Date(),
      updatedAt: new Date(),
    };
    setAgents(prev => {
      const updated = [...prev, newAgent];
      saveAgents(updated);
      return updated;
    });
    return newAgent;
  }, [saveAgents]);

  const updateAgent = useCallback((id: string, updates: Partial<Omit<CustomAgent, 'id' | 'createdAt'>>) => {
    setAgents(prev => {
      const updated = prev.map(a => 
        a.id === id ? { ...a, ...updates, updatedAt: new Date() } : a
      );
      saveAgents(updated);
      return updated;
    });
  }, [saveAgents]);

  const deleteAgent = useCallback((id: string) => {
    if (id === 'default') return; // 不能删除默认 agent
    setAgents(prev => {
      const updated = prev.filter(a => a.id !== id);
      saveAgents(updated);
      return updated;
    });
  }, [saveAgents]);

  const getAgent = useCallback((id: string) => {
    return agents.find(a => a.id === id);
  }, [agents]);

  return {
    agents,
    addAgent,
    updateAgent,
    deleteAgent,
    getAgent,
    defaultAgent: DEFAULT_AGENT,
  };
}
