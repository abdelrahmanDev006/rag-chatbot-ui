import os
from flask import Flask, request, jsonify
from flask_cors import CORS
from langchain_groq import ChatGroq
from langchain_cohere import CohereEmbeddings
from langchain_pinecone import PineconeVectorStore
from langchain_core.prompts import PromptTemplate
from langchain_core.documents import Document
from langchain_core.runnables import RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser
import tempfile
import pandas as pd
from PyPDF2 import PdfReader
import docx
app = Flask(__name__)
CORS(app)

# Credentials
from dotenv import load_dotenv
load_dotenv()

# API Keys are now loaded from the .env file.
# Make sure you have a .env file with GROQ_API_KEY, PINECONE_API_KEY, and COHERE_API_KEY.

# Initialize Models
embeddings = CohereEmbeddings(model="embed-english-v3.0")
vectorstore = PineconeVectorStore(index_name="rag-index", embedding=embeddings)
llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0.1)

# Create Chain
retriever = vectorstore.as_retriever()
from langchain_core.prompts import ChatPromptTemplate

prompt = ChatPromptTemplate.from_messages([
    ("system", "أنت مساعد ذكي ومحترف. تجيب دائماً باللغة العربية.\nإذا لم تجد الإجابة في السياق، أجب من معرفتك العامة.\n\n<context>\n{context}\n</context>"),
    ("human", "{input}")
])

def format_docs(docs):
    return "\n\n".join(doc.page_content for doc in docs)

retrieval_chain = (
    {"context": retriever | format_docs, "input": RunnablePassthrough()}
    | prompt
    | llm
    | StrOutputParser()
)

DATA_KEYWORDS = [
    'كم', 'عدد', 'عد', 'إجمالي', 'اجمالي', 'مجموع', 'متوسط', 'أكبر', 'اكبر',
    'أصغر', 'اصغر', 'أعلى', 'اعلى', 'أقل', 'اقل', 'نسبة', 'إحصائي', 'احصائي',
    'ترتيب', 'فلتر', 'بيانات', 'جدول', 'شيت', 'اكسيل', 'excel', 'xlsx',
    'الملف', 'عملاء', 'عميل', 'صفوف', 'أعمدة', 'اعمدة', 'سجل', 'سجلات',
    'حساب', 'احسب', 'قارن', 'المبيعات', 'الراتب', 'رواتب', 'فلوس', 'مبلغ',
    'الأسماء', 'الاسماء', 'قائمة', 'فيه', 'يوجد', 'موجود'
]

def needs_data_analysis(question):
    q_lower = question.lower().strip()
    for kw in DATA_KEYWORDS:
        if kw in q_lower:
            return True
    return False

def query_excel(question):
    if not os.path.exists("/app/latest_data.xlsx"):
        return None
    try:
        df = pd.read_excel("/app/latest_data.xlsx")
        print(f"[Excel Query] DataFrame: {len(df)} rows, columns: {list(df.columns)}")
        
        # Build a compact metadata description (no actual data sent to LLM)
        col_info = []
        for col in df.columns:
            dtype = str(df[col].dtype)
            if df[col].dtype == 'object':
                uniques = df[col].dropna().unique()
                if len(uniques) <= 15:
                    col_info.append(f"  - '{col}' (text): values = {list(uniques)}")
                else:
                    col_info.append(f"  - '{col}' (text): {len(uniques)} unique values, examples: {list(uniques[:5])}")
            else:
                col_info.append(f"  - '{col}' ({dtype}): min={df[col].min()}, max={df[col].max()}")
        
        cols_desc = "\n".join(col_info)
        
        code_prompt = ChatPromptTemplate.from_messages([
            ("system", f"""You are a Python data analyst. You have a pandas DataFrame called `df` with {len(df)} rows.

Columns:
{cols_desc}

Write a SINGLE Python expression or short code that answers the user's question.
Rules:
- The DataFrame variable is `df` (already loaded).
- Output ONLY the Python code, nothing else. No markdown, no explanation.
- The code must print() the answer in Arabic.
- Use exact column names with quotes: df['column_name']
- For counting rows, use len(df) or df.shape[0]
- For filtering, use exact values from the column info above."""),
            ("human", "{question}")
        ])
        
        code_chain = code_prompt | llm | StrOutputParser()
        code = code_chain.invoke({"question": question})
        
        # Clean the code
        code = code.strip()
        if code.startswith("```"):
            code = code.split("\n", 1)[1] if "\n" in code else code[3:]
        if code.endswith("```"):
            code = code[:-3]
        code = code.strip()
        
        print(f"[Excel Query] Generated code:\n{code}")
        
        # Execute the code safely
        import io
        import sys
        old_stdout = sys.stdout
        sys.stdout = buffer = io.StringIO()
        
        try:
            exec(code, {"df": df, "pd": pd, "print": print, "len": len})
        except Exception as exec_err:
            print(f"خطأ في تنفيذ الكود: {exec_err}")
        
        sys.stdout = old_stdout
        result = buffer.getvalue().strip()
        print(f"[Excel Query] Result: {result}")
        
        return result if result else None
    except Exception as e:
        print(f"Excel Query Error: {e}")
        import traceback
        traceback.print_exc()
        return None

@app.route('/webhook/chat', methods=['POST', 'OPTIONS'])
def chat():
    if request.method == 'OPTIONS':
        return '', 200
    
    data = request.json
    user_input = data.get('chatInput', '')
    
    if not user_input:
        return jsonify({"output": "الرجاء إرسال رسالة."})
    
    try:
        use_pandas = needs_data_analysis(user_input) and os.path.exists("/app/latest_data.xlsx")
        print(f"[Router] Question: {user_input}")
        print(f"[Router] Use Pandas Agent: {use_pandas}")
        
        response = None
        if use_pandas:
            response = query_excel(user_input)
            print(f"[Pandas Agent] Response: {response}")
            
        if not response:
            response = retrieval_chain.invoke(user_input)
        
        return jsonify({"output": response})
    except Exception as e:
        print(f"Error: {e}")
        return jsonify({"output": "عذراً، حدث خطأ أثناء معالجة طلبك."}), 500

def extract_text_from_file(filepath, filename):
    ext = filename.lower().split('.')[-1]
    content = ""
    try:
        if ext == 'pdf':
            reader = PdfReader(filepath)
            for page in reader.pages:
                text = page.extract_text()
                if text:
                    content += text + "\n"
        elif ext == 'docx':
            doc = docx.Document(filepath)
            for para in doc.paragraphs:
                content += para.text + "\n"
        elif ext in ['xlsx', 'xls']:
            xls = pd.ExcelFile(filepath)
            for sheet_name in xls.sheet_names:
                df = pd.read_excel(xls, sheet_name=sheet_name)
                content += f"\n--- ورقة العمل: {sheet_name} ---\n"
                for _, row in df.iterrows():
                    row_str = " | ".join([f"{col}: {val}" for col, val in row.items() if pd.notna(val)])
                    content += row_str + "\n"
        else:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
    except Exception as e:
        print(f"Extraction error: {e}")
    return content

@app.route('/webhook/upload', methods=['POST', 'OPTIONS'])
def upload():
    if request.method == 'OPTIONS':
        return '', 200
    
    if 'file' not in request.files:
        return jsonify({"error": "لا يوجد ملف في الطلب."}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "لم يتم اختيار ملف."}), 400
        
    filename = file.filename
    try:
        # Save file to a temporary location
        temp_dir = tempfile.gettempdir()
        filepath = os.path.join(temp_dir, filename)
        file.save(filepath)
        
        ext = filename.lower().split('.')[-1]
        if ext in ['xlsx', 'xls']:
            import shutil
            shutil.copy(filepath, "/app/latest_data.xlsx")
        
        # Extract text based on file type
        content = extract_text_from_file(filepath, filename)
        
        # Clean up
        if os.path.exists(filepath):
            os.remove(filepath)
            
        if not content or not content.strip():
            return jsonify({"error": "لم يتم العثور على نص في الملف أو الصيغة غير مدعومة."}), 400
            
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
        chunks = text_splitter.split_text(content)
        
        if not chunks:
            chunks = [content]
            
        docs = [Document(page_content=chunk, metadata={"source": filename}) for chunk in chunks]
        vectorstore.add_documents(docs)
        
        return jsonify({"message": "تم استيعاب الملف بنجاح."})
    except Exception as e:
        print(f"Error: {e}")
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5678)
