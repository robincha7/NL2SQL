import os
import pymysql
import pandas as pd
import google.generativeai as genai
from dotenv import load_dotenv
from sqlalchemy import create_engine  
from urllib.parse import quote_plus
from sqlalchemy import create_engine, text  # <--- text 추가

# 1. 환경 변수 로드 (API 키, DB 정보 가져오기)
load_dotenv()

GENAI_API_KEY = os.getenv("GOOGLE_API_KEY")
genai.configure(api_key=GENAI_API_KEY)

# 2. DB 연결 함수 (특수문자 & % 기호 완벽 해결 버전)
def get_data_from_db(sql_query):
    try:
        # 비밀번호 특수문자 처리
        password = quote_plus(os.getenv('DB_PASSWORD')) 
        db_url = f"mysql+pymysql://{os.getenv('DB_USER')}:{password}@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"
        
        engine = create_engine(db_url)
        
        with engine.connect() as conn:
            # ★ 핵심: text()로 감싸야 LIKE '%...%' 구문이 에러 안 남
            df = pd.read_sql(text(sql_query), conn)
            
        return df
        
    except Exception as e:
        return f"DB Error: {e}"
    
# 3. [추가] 조회된 데이터를 보고 사람처럼 대답하는 함수
def explain_result(user_question, df):
    # 데이터를 텍스트로 변환
    data_str = df.to_string()
    
    prompt = f"""
    [Situation]
    사용자가 질문을 했고, DB에서 데이터를 조회했습니다.
    이 데이터를 보고 사용자에게 자연스러운 한국어로 답변해 주세요.
    
    - 질문: {user_question}
    - 조회된 데이터:
    {data_str}
    
    [Rules]
    1. 데이터의 핵심 수치를 언급하며 문장으로 설명하세요.
    2. 비즈니스 보고서처럼 정중하고 명확하게 답변하세요.
    3. "SQL", "DataFrame" 같은 프로그래밍 용어는 쓰지 마세요.
    """
    
    # 설명 전용 모델 (일반 모드)
    model = genai.GenerativeModel('gemini-2.0-flash')
    response = model.generate_content(prompt)
    
    return response.text

# 3. AI 설정 (AI의 '뇌' - 페르소나, 족보, 규칙 총집합)
def ask_gemini(user_question):
    # ★ [족보 1] DB 스키마 & 용어 사전 (여기에 회사의 모든 지식을 넣습니다)
    schema_info = """
    [Table Schema]
    1. Product2 (Table)
       - ProductCode (PK): 제품 코드
       - Name: 제품명
       - Product_Group__c: 제품군 
         * [중요] 'Antenna'(안테나)라고 검색하면 안 됨. 아래 구체적인 그룹명을 사용해야 함.
         * 안테나 제품군: 'VSAT', 'TVRO', 'GX', 'FBB', 'Land Mobile', 'Maritime'
         * 부품/기타: 'Spare Parts', 'Accessories', 'Airtime'
    
    2. Serial__c (Table)  <-- (테이블 이름 주의: Serial__c)
       - Name: 시리얼 번호 (Primary Key)
       - Product_Code__c (FK): Product2와 연결
       - Account_2__c: 고객사 이름 (영어 법인명)
       - Sales_Date_2__c: 판매일자
       - Labor_Warranty_Expired_Date__c: 보증 만료일
       
    3. Case (Table)
       - CaseNumber: 접수 번호
       - Serial_number__c (FK): Serial__c 연결
       - Subject: 이슈 제목
       - Status: 상태 (Closed, New, In Progress)
    """

    # ★ [규칙 & 전략] 프롬프트 최적화
    system_prompt = f"""
    당신은 10년 차 데이터 분석가이자 SQL 전문가입니다.
    사용자의 질문을 듣고 실행 가능한 MySQL 쿼리를 작성하세요.
    
    {schema_info}
    
    [Search Strategy - 검색 전략]
    1. **한/영 자동 변환:** 사용자가 한국어로 기업명을 말해도, DB는 영어로 되어 있습니다.
       - '카니발' -> LIKE '%Carnival%'
       - '웨스트 마린' -> LIKE '%West Marine%'
       - '인텔리안' -> LIKE '%Intellian%'
       - '코스트코' -> LIKE '%Costco%'
       
    2. **날짜 개념 정의:**
       - '작년(Last Year)' = YEAR(Sales_Date_2__c) = YEAR(CURDATE()) - 1
       - '올해(This Year)' = YEAR(Sales_Date_2__c) = YEAR(CURDATE())
       - '최근 1년' = Sales_Date_2__c >= DATE_SUB(CURDATE(), INTERVAL 1 YEAR)
    
    [Rules]
    1. 오직 SQL 쿼리문만 출력하세요. (설명 X, 마크다운 ```sql 제거)
    2. 정확한 이름을 모를 땐 '=' 대신 `LIKE` 연산자를 적극 활용하세요.
    3. 그룹핑(GROUP BY) 시에는 반드시 제품명(p.Name)이나 그룹명(p.Product_Group__c)을 포함하세요.
    """

    model = genai.GenerativeModel(
        model_name='gemini-2.0-flash',
        system_instruction=system_prompt
    )

    response = model.generate_content(user_question)
    generated_sql = response.text.replace("```sql", "").replace("```", "").strip()
    
    print(f"\n[AI가 생성한 SQL]\n{generated_sql}\n")
    return generated_sql

# 4. 메인 실행 로직
if __name__ == "__main__":
    print("🤖 AI 데이터 분석가 가동 (종료하려면 'q' 입력)")
    
    while True:
        user_input = input("\n질문을 입력하세요: ")
        if user_input.lower() == 'q':
            break
            
        print("🔍 데이터를 찾고 있습니다...", end="\r")
        
        # 1. SQL 작성
        sql = ask_gemini(user_input)
        
        # 2. DB 조회
        if sql.startswith("SELECT"):
            result_df = get_data_from_db(sql)
            
            # 3. 결과 요약 및 답변 (여기가 바뀜!)
            if isinstance(result_df, pd.DataFrame) and not result_df.empty:
                print("\n" + "="*50)
                # 표도 보여주고 (선택사항)
                # print(result_df) 
                
                # ★ AI가 말로 설명하기
                answer = explain_result(user_input, result_df)
                print(f"🗣️ [답변]\n{answer}")
                print("="*50)
                
            else:
                print("\n😅 해당하는 데이터가 없거나 에러가 발생했습니다.")
                print(result_df) # 에러 메시지 출력
        else:
            print("SQL 생성에 실패했습니다.")