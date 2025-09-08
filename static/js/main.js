document.addEventListener('DOMContentLoaded', function() {
    // 全局变量
    let currentTaskId = null;
    let statusModal = new bootstrap.Modal(document.getElementById('statusModal'));
    let reviewPollingInterval = null;
    
    // 初始化加载可用合同类型
    fetchAvailableContractTypes();
    
    // 为动态和静态元素绑定事件监听器
    setupEventListeners();
    
    /**
     * 统一设置事件监听器
     */
    function setupEventListeners() {
        const reviewForm = document.getElementById('review-form');
        const checkResultBtn = document.getElementById('check-result-btn');
        const exportPdfBtn = document.getElementById('export-pdf-btn');
        const llmConfigForm = document.getElementById('llm-config-form');
        const createTypeForm = document.getElementById('create-type-form');
        // 新增：查看审查点按钮和关闭按钮
        const viewPointsBtn = document.getElementById('view-points-btn');
        const closePointsDisplayBtn = document.getElementById('close-points-display');

        if (reviewForm) {
            reviewForm.addEventListener('submit', submitReviewForm);
        }
        if (checkResultBtn) {
            checkResultBtn.addEventListener('click', checkReviewResult);
        }
        if (exportPdfBtn) {
            exportPdfBtn.addEventListener('click', exportToPdf);
        }
        if (llmConfigForm) {
            llmConfigForm.addEventListener('submit', updateLLMConfig);
        }
        if (createTypeForm) {
            createTypeForm.addEventListener('submit', handleCreateTypeForm);
        }
        // 新增事件监听
        if (viewPointsBtn) {
            viewPointsBtn.addEventListener('click', handleViewPointsClick);
        }
        if (closePointsDisplayBtn) {
            closePointsDisplayBtn.addEventListener('click', () => {
                document.getElementById('review-points-display').classList.add('d-none');
            });
        }
    }
    
    /**
     * 获取可用的合同审查类型
     */
    function fetchAvailableContractTypes() {
        fetch('/templates')
            .then(response => response.json())
            .then(data => {
                // 填充合同类型下拉框 (用于审查)
                const contractTypesSelect = document.getElementById('contract-type');
                // 新增：填充查看审查点的下拉框
                const existingTypesSelect = document.getElementById('existing-contract-types');

                contractTypesSelect.innerHTML = '<option value="" selected disabled>选择合同类型</option>';
                existingTypesSelect.innerHTML = '<option value="" selected disabled>请选择</option>';

                if (data.contract_types && data.contract_types.length > 0) {
                    data.contract_types.forEach(type => {
                        const option = document.createElement('option');
                        option.value = type;
                        option.textContent = type;
                        contractTypesSelect.appendChild(option.cloneNode(true));
                        existingTypesSelect.appendChild(option);
                    });
                } else {
                    const option = document.createElement('option');
                    option.value = "";
                    option.textContent = "无可用类型，请先创建";
                    option.disabled = true;
                    contractTypesSelect.appendChild(option.cloneNode(true));
                    existingTypesSelect.appendChild(option);
                }
            })
            .catch(error => {
                console.error('获取可用合同类型失败:', error);
                showModal('错误', '获取可用合同类型失败，请刷新页面重试。');
            });
    }

    /**
     * 处理创建新审查类型的表单提交
     */
    function handleCreateTypeForm(event) {
        event.preventDefault();

        const templateFile = document.getElementById('template-file').files[0];
        const contractType = document.getElementById('new-contract-type').value.trim();

        if (!templateFile) {
            showModal('提示', '请选择模板文件');
            return;
        }
        if (!contractType) {
            showModal('提示', '请输入新的合同类型名称');
            return;
        }

        const formData = new FormData();
        formData.append('template_file', templateFile);
        formData.append('contract_type', contractType);

        const createBtn = document.getElementById('create-type-btn');
        const originalBtnText = createBtn.innerHTML;
        createBtn.disabled = true;
        createBtn.innerHTML = `<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> 正在创建...`;

        fetch('/templates/create', {
            method: 'POST',
            body: formData
        })
        .then(response => response.json())
        .then(data => {
            if (data.success && data.task_id) {
                showModal('处理中', `已提交创建任务，任务ID: ${data.task_id}。正在等待结果...`);
                // 开始轮询创建审查点的任务
                startCreatePointsPolling(data.task_id, contractType);
            } else {
                showModal('错误', data.detail || '创建失败，请检查后台日志。');
            }
        })
        .catch(error => {
            showModal('错误', '创建请求失败，请稍后重试');
            console.error('创建审查类型失败:', error);
        })
        .finally(() => {
            // 恢复按钮状态
            createBtn.disabled = false;
            createBtn.innerHTML = originalBtnText;
        });
    }

    /**
     * 新增：开始轮询创建审查点的任务
     * @param {string} taskId - 任务ID
     * @param {string} contractType - 合同类型
     */
    function startCreatePointsPolling(taskId, contractType) {
        const pollingInterval = setInterval(() => {
            fetch(`/review/${taskId}`) // 复用获取审查结果的接口
                .then(response => response.json())
                .then(data => {
                    if (data.state === 'SUCCESS' || data.generated_report) { // 任务成功
                        clearInterval(pollingInterval);
                        showModal('成功', `成功为合同类型 "${contractType}" 创建了审查点。`);
                        fetchAvailableContractTypes(); // 刷新可用类型列表
                        document.getElementById('create-type-form').reset();
                        
                        // 假设成功的结果中包含 review_points
                        // 后端需要确保 /review/{task_id} 在创建审查点任务成功时能返回审查点
                        if (data.review_points) {
                            renderReviewPoints(contractType, data.review_points);
                        } else {
                            // 如果没有直接返回，可以尝试主动获取
                            handleViewPointsClick(contractType);
                        }
                    } else if (data.state === 'FAILURE') {
                        clearInterval(pollingInterval);
                        showModal('错误', data.error || '创建审查点任务失败。');
                    }
                    // 其他状态 (PENDING, PROGRESS) 则继续轮询
                })
                .catch(error => {
                    clearInterval(pollingInterval);
                    console.error('轮询创建任务失败:', error);
                    showModal('错误', '轮询创建任务结果失败。');
                });
        }, 3000); // 3秒轮询一次
    }

    /**
     * 新增：处理“查看审查点”按钮点击事件
     */
    function handleViewPointsClick(type) {
        const selectedType = typeof type === 'string' ? type : document.getElementById('existing-contract-types').value;
        if (!selectedType) {
            showModal('提示', '请先选择一个合同类型。');
            return;
        }

        const contentDiv = document.getElementById('review-points-content');
        contentDiv.innerHTML = `
            <div class="d-flex align-items-center">
                <div class="spinner-border spinner-border-sm me-2" role="status"></div>
                <span>正在加载...</span>
            </div>`;
        document.getElementById('review-points-display').classList.remove('d-none');
        document.getElementById('current-points-type').textContent = selectedType;

        fetch(`/templates/${selectedType}/points`)
            .then(response => {
                if (!response.ok) {
                    return response.json().then(err => { throw err; });
                }
                return response.json();
            })
            .then(data => {
                // 直接使用返回的审查点数据
                renderReviewPoints(selectedType, data);
            })
            .catch(error => {
                const errorMsg = error.detail || '获取审查点失败，请检查网络或后台服务。';
                console.error('获取审查点失败:', error);
                showModal('错误', errorMsg);
                contentDiv.innerHTML = `<div class="alert alert-danger">${errorMsg}</div>`;
            });
    }

    /**
     * 新增：渲染审查点列表
     * @param {string} contractType - 合同类型名称
     * @param {object} points - 审查点对象，按风险等级分类
     */
    function renderReviewPoints(contractType, points) {
        const displayDiv = document.getElementById('review-points-display');
        const contentDiv = document.getElementById('review-points-content');
        const titleSpan = document.getElementById('current-points-type');

        titleSpan.textContent = contractType;

        if (!points || Object.keys(points).length === 0) {
            contentDiv.innerHTML = '<p class="text-muted">未找到该类型的审查点。</p>';
            displayDiv.classList.remove('d-none');
            return;
        }

        let pointsHtml = '';
        const riskLevels = ['高风险', '中风险', '低风险'];

        riskLevels.forEach(level => {
            if (points[level] && points[level].length > 0) {
                const riskClass = 
                    level === "高风险" ? "risk-high" : 
                    level === "中风险" ? "risk-medium" : "risk-low";
                
                pointsHtml += `
                    <div class="card mb-3">
                        <div class="card-header ${riskClass.replace('risk-', 'bg-')} text-black">${level}</div>
                        <ul class="list-group list-group-flush">
                `;
                points[level].forEach(point => {
                    pointsHtml += `<li class="list-group-item"><strong>${point.title}:</strong> ${point.content}</li>`;
                });
                pointsHtml += '</ul></div>';
            }
        });

        if (pointsHtml === '') {
            contentDiv.innerHTML = '<p class="text-muted">未找到该类型的审查点。</p>';
        } else {
            contentDiv.innerHTML = pointsHtml;
        }
        
        displayDiv.classList.remove('d-none');
    }

    /**
     * 提交审查表单
     */
    function submitReviewForm(event) {
        event.preventDefault();
        
        const contractFile = document.getElementById('contract-file').files[0];
        const contractType = document.getElementById('contract-type').value;
        const perspective = document.getElementById('perspective').value;
        
        if (!contractFile || !contractType || !perspective) {
            showModal('提示', '请确保已选择合同文件、合同类型和审查立场。');
            return;
        }
        
        const formData = new FormData();
        formData.append('contract_file', contractFile);
        formData.append('contract_type', contractType);
        formData.append('perspective', perspective);
        
        const statusElement = document.getElementById('review-status');
        statusElement.classList.remove('d-none');
        document.getElementById('review-results').classList.add('d-none');
        
        fetch('/review', {
            method: 'POST',
            body: formData
        })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    currentTaskId = data.task_id;
                    document.getElementById('task-id').textContent = currentTaskId;
                    showModal('提交成功', '合同审查任务已提交，正在后台处理。');
                    startReviewPolling(currentTaskId);
                } else {
                    statusElement.classList.add('d-none');
                    showModal('错误', data.detail || '提交审查任务失败');
                }
            })
            .catch(error => {
                statusElement.classList.add('d-none');
                console.error('提交审查任务失败:', error);
                showModal('错误', '提交审查请求失败，请稍后重试');
            });
    }
    
    /**
     * 查询审查结果
     */
    function checkReviewResult() {
        if (!currentTaskId) {
            showModal('提示', '没有正在进行的审查任务');
            return;
        }
        
        fetch(`/review/${currentTaskId}`)
            .then(response => response.json())
            .then(data => {
                // 检查任务是否完成 (success 字段可能不存在于中间状态)
                if (data.generated_report) {
                    document.getElementById('review-status').classList.add('d-none');
                    document.getElementById('review-results').classList.remove('d-none');
                    renderSummary(data);
                    renderDetailReport(data);
                    renderIssues(data);
                    showModal('完成', '合同审查任务已完成，结果已展示。');
                    if(reviewPollingInterval) clearInterval(reviewPollingInterval);
                } else {
                    showModal('进行中', data.message || '审查任务尚未完成，请稍后。');
                }
            })
            .catch(error => {
                console.error('查询审查结果失败:', error);
                showModal('错误', '查询审查结果失败，请稍后重试');
            });
    }
    
    /**
     * 开始审查任务轮询
     */
    function startReviewPolling(taskId) {
        if (reviewPollingInterval) clearInterval(reviewPollingInterval);

        reviewPollingInterval = setInterval(() => {
            fetch(`/review/${taskId}`)
                .then(response => response.json())
                .then(data => {
                    // 轮询时，只在任务成功且有最终报告时停止
                    if (data.generated_report) {
                        clearInterval(reviewPollingInterval);
                        showModal('完成', '合同审查任务已完成，结果已自动加载。');
                        document.getElementById('review-status').classList.add('d-none');
                        document.getElementById('review-results').classList.remove('d-none');
                        renderSummary(data);
                        renderDetailReport(data);
                        renderIssues(data);
                    } else {
                        // 可以选择性地更新进度信息
                        const statusMsg = document.getElementById('review-status-message');
                        if(statusMsg) {
                            statusMsg.textContent = data.message || '任务处理中...';
                        }
                    }
                })
                .catch(error => {
                    console.error('轮询查询失败:', error);
                    clearInterval(reviewPollingInterval); // 出错时停止轮询
                });
        }, 5000); // 5秒轮询一次
    }

    /**
     * 更新LLM配置
     */
    function updateLLMConfig(event) {
        event.preventDefault();
        const modelName = document.getElementById('model-name').value.trim();
        const baseUrl = document.getElementById('base-url').value.trim();
        const apiKey = document.getElementById('api-key').value.trim();
        if (!modelName || !baseUrl) {
            showModal('提示', '请输入模型名称和API地址');
            return;
        }
        const config = {
            model_name: modelName,
            base_url: baseUrl
        };
        if (apiKey) {
            config.api_key = apiKey;
        }
        
        fetch('/config/llm', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(config)
        })
        .then(response => response.json())
        .then(data => {
            showModal(data.success ? '成功' : '失败', data.message || '配置更新操作完成');
            if (data.success) {
                document.getElementById('api-key').value = '';
            }
        })
        .catch(error => {
            console.error('更新LLM配置失败:', error);
            showModal('错误', '更新配置请求失败，请检查网络或后台服务。');
        });
    }

    // --- 保持不变的辅助函数 ---
    function renderSummary(data) {
        const summaryContainer = document.getElementById('summary-content');
        
        if (!data.summary) {
            summaryContainer.innerHTML = '<div class="alert alert-warning">未找到摘要信息</div>';
            return;
        }
        
        const summary = data.summary;

        // 渲染markdown格式的合同总体概况
        let overviewHtml = summary.overview
            ? DOMPurify.sanitize(marked.parse(summary.overview))
            : '<span class="text-muted">无</span>';

        // 创建摘要HTML（去除风险评估栏和符合要求的条款一栏）
        let summaryHtml = `
            <div class="card mb-3">
                <div class="card-header bg-light">合同总体概况</div>
                <div class="card-body">
                    <div class="markdown-body">${overviewHtml}</div>
                </div>
            </div>
            
            <div class="card mb-3">
                <div class="card-header bg-danger text-white">不符合要求的条款 (${summary.non_compliant_clauses.length})</div>
                <div class="card-body">
                    <ul class="list-group list-group-flush">
        `;

        // 添加不符合条款
        summary.non_compliant_clauses.forEach(clause => {
            const riskClass = 
                clause.risk_level === "高风险" ? "risk-high" : 
                clause.risk_level === "中风险" ? "risk-medium" : "risk-low";
            
            summaryHtml += `
                <li class="list-group-item">
                    <div class="d-flex justify-content-between align-items-center">
                        <span>${clause.title}</span>
                        <span class="${riskClass}">${clause.risk_level}</span>
                    </div>
                </li>
            `;
        });

        if (summary.non_compliant_clauses.length === 0) {
            summaryHtml += `<li class="list-group-item text-muted">无</li>`;
        }

        summaryHtml += `
                    </ul>
                </div>
            </div>
        `;

        summaryContainer.innerHTML = summaryHtml;
    }
    
    /**
     * 渲染详细报告
     */
    function renderDetailReport(data) {
        const detailsContainer = document.getElementById('details-content');
        
        if (!data.generated_report) {
            detailsContainer.innerHTML = '<div class="alert alert-warning">未找到详细报告</div>';
            return;
        }
        
        // 使用marked库渲染Markdown内容
        // 先使用DOMPurify净化内容以防XSS
        const sanitizedHtml = DOMPurify.sanitize(marked.parse(data.generated_report));
        
        detailsContainer.innerHTML = `<div class="markdown-body">${sanitizedHtml}</div>`;
    }
    
    /**
     * 渲染问题条款
     */
    function renderIssues(data) {
        const issuesContainer = document.getElementById('issues-content');
        
        if (!data.review_details || data.review_details.length === 0) {
            issuesContainer.innerHTML = '<div class="alert alert-warning">未找到问题条款信息</div>';
            return;
        }
        
        // 过滤出不符合的条款
        const issues = data.review_details.filter(item => !item.is_compliant);
        
        if (issues.length === 0) {
            issuesContainer.innerHTML = '<div class="alert alert-success">所有条款均符合要求</div>';
            return;
        }
        
        // 按风险等级排序
        const sortedIssues = [...issues].sort((a, b) => {
            const riskOrder = { "高风险": 0, "中风险": 1, "低风险": 2 };
            return riskOrder[a.risk_level] - riskOrder[b.risk_level];
        });
        
        let issuesHtml = '';
        
        // 创建问题条款HTML
        sortedIssues.forEach(issue => {
            const riskClass = 
                issue.risk_level === "高风险" ? "risk-high" : 
                issue.risk_level === "中风险" ? "risk-medium" : "risk-low";
            
            issuesHtml += `
                <div class="issue-item mb-4">
                    <div class="d-flex justify-content-between">
                        <h5>${issue.title}</h5>
                        <span class="badge ${riskClass.replace('risk-', 'bg-')}">${issue.risk_level}</span>
                    </div>
                    
                    ${issue.problematic_text ? `
                    <div class="mb-2">
                        <h6>问题文本:</h6>
                        <div class="problematic-text p-2 bg-light rounded">${issue.problematic_text}</div>
                    </div>
                    ` : ''}
                    
                    <div class="mb-2">
                        <h6>问题描述:</h6>
                        <p>${issue.issue_description || '未提供问题描述'}</p>
                    </div>
                    
                    <div>
                        <h6>建议修改:</h6>
                        <p>${issue.recommendation || '未提供修改建议'}</p>
                    </div>
                </div>
            `;
        });
        
        issuesContainer.innerHTML = issuesHtml;
    }
    
    /**
     * 导出为PDF
     */
    function exportToPdf() {
        // 在真实应用中，这里应该使用如html2pdf.js或jsPDF库来生成PDF
        showModal('功能提示', '导出PDF功能尚在开发中');
        // 实际实现方式:
        // 1. 收集当前报告内容
        // 2. 使用html2pdf.js或类似库转换为PDF
        // 3. 触发下载
    }
    
    /**
     * 显示模态框
     */
    function showModal(title, message) {
        document.getElementById('statusModalLabel').textContent = title;
        document.getElementById('status-modal-body').textContent = message;
        statusModal.show();
    }
});