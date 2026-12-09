(() => {
  const swagger = document.getElementById("swagger-ui");
  const labels = new Map(Object.entries({
    "Try it out": "试用",
    "Execute": "执行",
    "Cancel": "取消",
    "Clear": "清空",
    "Reset": "重置",
    "Parameters": "参数",
    "No parameters": "无参数",
    "Request body": "请求体",
    "Request URL": "请求地址",
    "Responses": "响应",
    "Server response": "服务器响应",
    "Response body": "响应内容",
    "Response headers": "响应头",
    "Example Value": "示例值",
    "Schema": "数据结构",
    "Schemas": "数据结构",
    "Code": "状态码",
    "Description": "说明",
    "Details": "详情",
    "Links": "链接",
    "No links": "无链接",
    "Media type": "媒体类型",
    "Request duration": "请求耗时",
    "Download": "下载",
    "Expand all": "全部展开",
    "Collapse all": "全部折叠",
  }));

  function translateText(node) {
    const translation = labels.get(node.data.trim());
    if (translation && !node.parentElement?.closest("pre, code, textarea, input, select, script")) {
      node.data = node.data.replace(node.data.trim(), translation);
    }
  }

  function translate(node) {
    if (node.nodeType === Node.TEXT_NODE) {
      translateText(node);
      return;
    }
    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      translateText(walker.currentNode);
    }
  }

  // Swagger renders operation controls after the page and after each interaction.
  const observer = new MutationObserver((records) => {
    for (const record of records) {
      if (record.type === "characterData") {
        translateText(record.target);
      } else {
        record.addedNodes.forEach(translate);
      }
    }
  });
  observer.observe(swagger, { childList: true, subtree: true, characterData: true });
  translate(swagger);
})();
