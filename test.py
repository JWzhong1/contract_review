from app.utils.document import read_doc

text = read_doc("data/uploads/【对下】【数众】智能一体机合同审查大模型构建技术服务采购合同（修）.docx")
print(text[:1000])  # 打印前1000个字符以检查内容

