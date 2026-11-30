#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
import hashlib
import re
import json
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse
from typing import Set

sys.path.append(os.path.abspath("Function"))
import download_link_scraper  # 修改为新的模块名
import mod_time
class ConfigError(RuntimeError):
    pass


# model_name 允许字母、数字、-、_、.
SAFE_NAME_RE = re.compile(r"[A-Za-z0-9_\.\-]+$")


def sha256_file(path: Path) -> str:
    if not path.exists():
        raise ConfigError(f"本地模型文件不存在：{path}")
    if not path.is_file():
        raise ConfigError(f"本地模型路径不是文件：{path}")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_filename_from_url(url: str) -> str:
    try:
        p = urlparse(url)
    except Exception as e:
        raise ConfigError(f"无法解析 model_cloud_path URL：{url}（{e}）")
    if p.scheme not in ("http", "https"):
        raise ConfigError(f"model_cloud_path 必须是 http/https 链接：{url}")
    filename = Path(p.path).name
    if not filename:
        raise ConfigError(f"无法从链接中解析文件名：{url}")
    return filename


'''def name_variants(name: str) -> set:
    """
    仅用于匹配时生成 'B 尺寸等价' 变体（作用于最后一个 ...B 片段的数字部分）：
      - 1_5B <-> 1.5B <-> 15B
      - 7B   <-> 7.0B <-> 7_0B
    注意：model_name 本身仍不允许包含 '.'，这里只是为了匹配产生 '.' 形式。
    """
    variants = {name}

    # 找最后一个形如 数字([._]数字)? + 'B' 的片段（允许下划线或点）
    m_iter = list(re.finditer(r"(\d+(?:[._]\d+)?)B", name))
    if not m_iter:
        return variants
    m = m_iter[-1]
    num = m.group(1)
    start, end = m.span(1)  # 只替换数字部分

    def replace_num(new_num: str) -> str:
        return name[:start] + new_num + name[end:]

    # 标准化：内部统一用点进行派生
    num_std = num.replace("_", ".") if "_" in num else num

    # 产出：点号形式与下划线形式
    variants.add(replace_num(num_std))                      # 例如 1.5
    variants.add(replace_num(num_std.replace(".", "_")))    # 例如 1_5

    if "." in num_std:
        # 1.5 -> 15（只在一位小数更有意义）
        int_part, frac = num_std.split(".", 1)
        if len(frac) == 1:
            collapsed = int_part + frac                     # 15
            variants.add(replace_num(collapsed))
    else:
        # 纯整数：展开为一位小数
        if len(num_std) >= 2:
            dotted = num_std[:-1] + "." + num_std[-1]       # 15 -> 1.5
            variants.add(replace_num(dotted))
            variants.add(replace_num(dotted.replace(".", "_")))
        # 单个数字：x -> x.0 / x_0
        if len(num_std) == 1:
            dotted0 = num_std + ".0"                        # 7 -> 7.0
            variants.add(replace_num(dotted0))
            variants.add(replace_num(dotted0.replace(".", "_")))

    return variants'''


def name_variants(name: str) -> Set[str]:
    """
    仅用于匹配时生成变体：
    - 只考虑“去掉数字之间的小数点”：2.5 -> 25
    - 仍然只对最后一个 ...B 数字片段额外生成去点形式：1.5B -> 15B
    不考虑 '_' 形式；不做迭代/次数限制。
    """
    variants: Set[str] = {name}

    # (1) 全局：去掉所有 “数字.数字” 里的小数点（用于 Qwen2.5 -> Qwen25 这类）
    no_dot_all = re.sub(r"(?<=\d)\.(?=\d)", "", name)
    variants.add(no_dot_all)

    # (2) 兼容：只作用于最后一个 ...B 片段的数字部分，补一个去点形式（可选但很安全）
    m_iter = list(re.finditer(r"(\d+(?:\.\d+)?)B", name))
    if not m_iter:
        return variants
    m = m_iter[-1]
    num = m.group(1)
    start, end = m.span(1)

    # 仅生成“去掉小数点”的版本：1.5B -> 15B
    if "." in num:
        collapsed = num.replace(".", "")
        variants.add(name[:start] + collapsed + name[end:])

    return variants

def validate_model_paths(model_info: dict):
    """
    1) 校验 model_name 合法字符（不允许 '.'）
    2) 校验本地/云端 zip 文件名完全一致
    3) 文件名与 model_name 的基本匹配（以 '任一变体-' 开头；若 omc 则包含 '-OMC-'）
    4) 目录匹配：允许 '15B' 与 '1_5B'/'1.5B'（及 '7B' 与 '7.0B'/'7_0B'）等价，
       只要本地父目录或云端 URL 路径段中，'等于' model_name 的任一变体即可。
    """
    required_keys = [
        "model_name", "model_local_path", "model_cloud_path",
        "model_format"
    ]
    for k in required_keys:
        if k not in model_info or not str(model_info[k]).strip():
            raise ConfigError(f"缺少必要字段或为空：{k}")

    model_name = str(model_info["model_name"]).strip()
    local_path = Path(model_info["model_local_path"]).expanduser()
    cloud_url = str(model_info["model_cloud_path"]).strip()
    model_format = str(model_info["model_format"]).strip().lower()
    
    # 1) model_name 字符检查（允许 '.'）
    if not SAFE_NAME_RE.fullmatch(model_name):
        raise ConfigError(
            f"非法的 model_name: {model_name}（只允许字母、数字、-、_、. ）"
        )


    # 2) 文件名一致与 .zip 校验
    local_filename = local_path.name
    cloud_filename = extract_filename_from_url(cloud_url)
    if local_filename != cloud_filename:
        raise ConfigError(
            f"本地与云端文件名不一致：\n"
            f"  local : {local_filename}\n"
            f"  cloud : {cloud_filename}\n"
            f"要求二者完全一致（例如：Qwen25-7B-Instruct-OMC-20251024.zip）"
        )
    if not local_filename.lower().endswith(".zip"):
        raise ConfigError(f"模型归档必须为 .zip 文件，当前：{local_filename}")

    # 3) 文件名与 model_name 的基本匹配（以任一变体开头）
    acceptable_names = name_variants(model_name)
    if not any(local_filename.startswith(f"{cand}-") for cand in acceptable_names):
        raise ConfigError(
            "文件名与 model_name 的允许变体不匹配：\n"
            f"  允许名称集合：{sorted(acceptable_names)}\n"
            f"  文件名      ：{local_filename}\n"
            f"要求文件名以上述任一名称+'-' 开头"
        )

    '''if model_format == "omc" and "-OMC-" not in local_filename.upper():
        raise ConfigError(
            f"model_format=omc 时，文件名需包含 '-OMC-' 片段：{local_filename}"
        )'''

    # 4) 目录匹配（宽松变体匹配）
    parents_names = {p.name for p in local_path.parents}  # 本地父目录集合
    local_ok = any(cand in parents_names for cand in acceptable_names)

    cloud_parts = [part for part in Path(urlparse(cloud_url).path).parts if part not in ("/", "")]
    cloud_ok = any(cand in cloud_parts for cand in acceptable_names)

    if not local_ok:
        raise ConfigError(
            "本地路径父目录中未发现等于以下任一允许名称的目录：\n"
            f"  允许名称集合：{sorted(acceptable_names)}\n"
            f"  本地路径     ：{local_path}"
        )
    if not cloud_ok:
        raise ConfigError(
            "云端链接路径中未发现等于以下任一允许名称的目录段：\n"
            f"  允许名称集合：{sorted(acceptable_names)}\n"
            f"  云端链接     ：{cloud_url}"
        )

    if not local_path.exists():
        raise ConfigError(f"本地模型文件不存在：{local_path}")

    return local_path, cloud_filename


def process_model_info(model_info):
    # 先做路径与命名检查
    local_path, filename = validate_model_paths(model_info)

    # 仅获取下载链接
    model_page_link = model_info["model_cloud_path"]
    download_link = download_link_scraper.get_download_link(model_page_link)
    if not download_link:
        raise ConfigError("获取下载直链失败：请检查 model_cloud_path 源页面是否可访问/结构是否变化")

    # 计算本地文件的SHA256
    file_digest = sha256_file(local_path)
    print("Finish hash value compute")

    model_name = model_info["model_name"]
    file_size = os.path.getsize(local_path)

    update_time = model_info.get("update_time", "")
    modified_at = update_time if update_time else mod_time.get_iso8601_time_with_ns()

    model_json = {
        "name": model_name,
        "type": model_info.get("model_type", ""),
        "model_version": model_info.get("model_version", ""),
        "ddk_version": model_info.get("ddk_version", ""),
        "download": download_link,
        "modified_at": modified_at,
        "owned_by": model_info.get("owner", ""),
        "size": file_size,
        "digest": file_digest,
        "details": {
            "format": model_info.get("model_format", ""),
            "family": model_info.get("family", ""),
            "families": model_info.get("families", []),
            "task": model_info.get("task", ""),
            "function": model_info.get("function", ""),
            "license": model_info.get("license", ""),
            "context_length": model_info.get("context_length", ""),
            "parameter_size": model_info.get("parameter_size", ""),
            "quantization_level": model_info.get("quantization_level", "")
        }
    }

    output_dir = "model_json_out"
    os.makedirs(output_dir, exist_ok=True)

    today = datetime.now().strftime("%Y%m%d")
    input_filename = Path(sys.argv[1]).stem
    if not input_filename.endswith("-in"):
        raise ConfigError(f"输入文件名必须以 '-in' 结尾，但收到：{input_filename}")
    base_name = input_filename[:-3]

    output_base = f"{base_name}-{today}"
    output_filename = f"{output_base}.json"
    counter = 0
    while os.path.exists(os.path.join(output_dir, output_filename)):
        counter += 1
        output_filename = f"{output_base}_{counter}.json"

    output_path = os.path.join(output_dir, output_filename)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(model_json, f, indent=4, ensure_ascii=False)

    print(f"Successfully saved to: {output_path}")


def main():
    if len(sys.argv) != 2:
        print("Usage: python gen_model_json.py file-in.json")
        sys.exit(1)

    input_file = sys.argv[1]
    if not input_file.endswith(".json"):
        print("Error: Input file must be a JSON file")
        sys.exit(1)

    try:
        with open(input_file, "r", encoding="utf-8") as f:
            model_info = json.load(f)
        process_model_info(model_info)
    except FileNotFoundError:
        print(f"Error: File '{input_file}' not found")
        sys.exit(1)
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON format in '{input_file}'")
        sys.exit(1)
    except ConfigError as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
