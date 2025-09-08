import setuptools

# 从 requirements.txt 读取依赖
with open("requirements.txt") as f:
    install_requires = f.read().splitlines()

setuptools.setup(
    name="contract_review_app",
    version="0.1.0",
    author="Awei",  # 替换为您的名字
    author_email="1556109344@qq.com",  # 替换为您的邮箱
    description="一个基于Celery的合同审查应用",
    long_description=open('README.md', encoding='utf-8').read(),
    long_description_content_type="text/markdown",
    url="https://github.com/JWzhong1/contract_review.git",  # 替换为您的项目URL
    packages=setuptools.find_packages(),
    include_package_data=True,  # 包含 MANIFEST.in 中指定的文件
    install_requires=install_requires,
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License", # 根据您的许可证修改
        "Operating System :: OS Independent",
    ],
    python_requires='>=3.8',
)